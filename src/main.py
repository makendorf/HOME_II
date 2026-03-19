"""
Главный FastAPI сервис для умного дома с ИИ

Точка входа приложения, предоставляющая API endpoints для:
- Home Assistant (отправка данных)
- Яндекс Станции (webhook запросы)
- Управления устройствами
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic_settings import BaseSettings
from typing import Optional
import uvicorn

from models import (
    HAConfig, LLMConfig, YandexConfig,
    DeviceState, DeviceAction, AIResponse,
    APIResponse, DevicesResponse, ActionResponse,
    YandexRequest, YandexResponse, HADataPayload
)
from ha_connector import HAConnector
from llm_client import LLMClient
from ai_assistant import AIAssistant
from yandex_handler import YandexHandler

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AppSettings(BaseSettings):
    """Настройки приложения из переменных окружения"""
    
    # Home Assistant
    HA_URL: str = "http://localhost:8123"
    HA_TOKEN: str = ""
    
    # LMStudio
    LLM_URL: str = "http://localhost:1234"
    LLM_MODEL: str = "qwen-2.5-7b"
    LLM_MAX_TOKENS: int = 1024
    LLM_TEMPERATURE: float = 0.7
    
    # Приложение
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = False
    
    class Config:
        env_file = ".env"


# Глобальные переменные для компонентов
ha_connector: Optional[HAConnector] = None
llm_client: Optional[LLMClient] = None
ai_assistant: Optional[AIAssistant] = None
yandex_handler: Optional[YandexHandler] = None
device_cache: list[DeviceState] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление жизненным циклом приложения"""
    global ha_connector, llm_client, ai_assistant, yandex_handler
    
    logger.info("Инициализация приложения...")
    
    # Загрузка настроек
    settings = AppSettings()
    
    # Инициализация компонентов
    ha_config = HAConfig(
        url=settings.HA_URL,
        token=settings.HA_TOKEN
    )
    
    llm_config = LLMConfig(
        url=settings.LLM_URL,
        model=settings.LLM_MODEL,
        max_tokens=settings.LLM_MAX_TOKENS,
        temperature=settings.LLM_TEMPERATURE
    )
    
    yandex_config = YandexConfig()
    
    # Создание компонентов
    ha_connector = HAConnector(ha_config)
    llm_client = LLMClient(llm_config)
    ai_assistant = AIAssistant(ha_connector, llm_client)
    yandex_handler = YandexHandler(
        session_timeout=yandex_config.session_timeout,
        enable_logging=yandex_config.enable_logging
    )
    
    # Проверка подключений
    ha_available = await ha_connector.health_check()
    llm_available = await llm_client.health_check()
    
    logger.info(f"Home Assistant: {'доступен' if ha_available else 'недоступен'}")
    logger.info(f"LMStudio: {'доступен' if llm_available else 'недоступен'}")
    
    yield
    
    # Очистка при закрытии
    logger.info("Закрытие приложения...")
    await llm_client.close()
    await ha_connector.disconnect_websocket()


# Создание FastAPI приложения
app = FastAPI(
    title="Умный дом с ИИ",
    description="Сервис управления умным домом на основе ИИ-модели Qwen",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# Health Check Endpoints
# ============================================================================

@app.get("/api/health", tags=["Health"])
async def health_check() -> dict:
    """Проверка состояния сервиса"""
    ha_ok = await ha_connector.health_check() if ha_connector else False
    llm_ok = await llm_client.health_check() if llm_client else False
    
    return {
        "status": "healthy" if ha_ok and llm_ok else "degraded",
        "llm_available": llm_ok,
        "ha_connected": ha_ok,
        "devices_cached": len(device_cache)
    }


@app.get("/api/ready", tags=["Health"])
async def readiness_check() -> dict:
    """Проверка готовности сервиса"""
    return {"ready": True}


# ============================================================================
# Home Assistant Endpoints
# ============================================================================

@app.post("/api/ha/data", tags=["Home Assistant"])
async def receive_ha_data(payload: HADataPayload) -> APIResponse:
    """
    Получение данных от Home Assistant
    
    Home Assistant отправляет состояния устройств через REST команду.
    """
    global device_cache
    
    logger.info(f"Получены данные от HA: {len(payload.devices)} устройств")
    
    # Обновляем кэш устройств
    device_cache = payload.devices
    
    return APIResponse(
        success=True,
        message=f"Получено {len(payload.devices)} устройств",
        data={"timestamp": payload.timestamp}
    )


@app.get("/api/ha/devices", response_model=DevicesResponse, tags=["Home Assistant"])
async def get_devices(refresh: bool = False) -> DevicesResponse:
    """
    Получение списка устройств
    
    Args:
        refresh: Принудительно обновить кэш из HA
    """
    global device_cache
    
    if refresh or not device_cache:
        try:
            device_cache = await ha_connector.get_states()
        except Exception as e:
            logger.error(f"Ошибка получения устройств: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    return DevicesResponse(
        success=True,
        message=f"Найдено {len(device_cache)} устройств",
        data={"count": len(device_cache)},
        devices=device_cache
    )


@app.post("/api/ha/device/{entity_id}/action", response_model=ActionResponse, tags=["Home Assistant"])
async def execute_device_action(entity_id: str, action: DeviceAction) -> ActionResponse:
    """
    Выполнение действия над устройством
    
    Args:
        entity_id: ID устройства
        action: Действие для выполнения
    """
    try:
        # Переопределяем entity_id из пути
        action.entity_id = entity_id
        
        success = await ha_connector.execute_action(action)
        
        return ActionResponse(
            success=success,
            message=f"Действие {'выполнено' if success else 'не выполнено'}",
            action=action,
            result="success" if success else "failed"
        )
    except Exception as e:
        logger.error(f"Ошибка выполнения действия: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Yandex Station Endpoints
# ============================================================================

@app.post("/api/yandex/webhook", response_model=YandexResponse, tags=["Yandex"])
async def yandex_webhook(request: YandexRequest, 
                         background_tasks: BackgroundTasks) -> YandexResponse:
    """
    Webhook для Яндекс Станции
    
    Основной endpoint для обработки голосовых команд от Яндекс Диалогов.
    """
    try:
        # Парсим запрос
        parsed = yandex_handler.parse_request(request.model_dump())
        session_id = parsed['session_id']
        command = parsed['command']
        
        # Получаем или создаем сессию
        session_data = yandex_handler.session_manager.get_session(session_id)
        if not session_data:
            session_data = yandex_handler.session_manager.create_session(session_id)
        
        # Обработка приветствия
        if command.lower() in ['привет', 'здравствуй', 'алиса', 'ок алиса']:
            response_data = yandex_handler.create_welcome_response(parsed)
            return YandexResponse(**response_data)
        
        # Обработка подтверждения
        if session_data.get('pending_actions'):
            confirmation_response = yandex_handler.handle_confirmation(parsed, session_data)
            
            # Если подтверждено, выполняем действия
            if 'actions' in confirmation_response.get('response', {}):
                pending_actions = session_data.pop('pending_actions', [])
                
                # Выполняем действия в фоне
                async def execute_pending():
                    results = await ai_assistant.execute_actions(pending_actions)
                    logger.info(f"Результаты выполнения: {results}")
                
                background_tasks.add_task(execute_pending)
            
            return YandexResponse(**confirmation_response)
        
        # Основная обработка команды через ИИ
        ai_response = await ai_assistant.process_command(command)
        
        # Если требуется подтверждение, сохраняем действия в сессии
        if ai_response.needs_confirmation and ai_response.actions:
            session_data['pending_actions'] = ai_response.actions
            yandex_handler.session_manager.update_session(session_id, session_data)
        
        # Добавляем в историю
        yandex_handler.session_manager.add_to_history(
            session_id, 
            command, 
            ai_response.response
        )
        
        # Если не требуется подтверждение, выполняем действия сразу
        if ai_response.actions and not ai_response.needs_confirmation:
            async def execute_immediate():
                results = await ai_assistant.execute_actions(ai_response.actions)
                logger.info(f"Результаты выполнения: {results}")
            
            background_tasks.add_task(execute_immediate)
        
        # Создаем ответ для Яндекс
        response_data = yandex_handler.create_response(parsed, ai_response, session_data)
        
        return YandexResponse(**response_data)
        
    except Exception as e:
        logger.error(f"Ошибка обработки webhook: {e}", exc_info=True)
        
        parsed = yandex_handler.parse_request(request.model_dump())
        error_response = yandex_handler.create_error_response(
            parsed,
            "произошла ошибка при обработке запроса"
        )
        return YandexResponse(**error_response)


@app.get("/api/yandex/session/{session_id}/history", tags=["Yandex"])
async def get_session_history(session_id: str) -> APIResponse:
    """Получение истории сессии"""
    history = yandex_handler.get_session_history(session_id)
    return APIResponse(
        success=True,
        message=f"История из {len(history)} записей",
        data={"history": history}
    )


# ============================================================================
# AI Assistant Endpoints
# ============================================================================

@app.post("/api/ai/process", response_model=AIResponse, tags=["AI"])
async def process_command(command: str, use_cache: bool = True) -> AIResponse:
    """
    Обработка команды через ИИ
    
    Прямой вызов ИИ для обработки команды (для тестирования).
    """
    if not ai_assistant:
        raise HTTPException(status_code=503, detail="AI ассистент не инициализирован")
    
    return await ai_assistant.process_command(command, use_cache)


@app.get("/api/ai/devices", tags=["AI"])
async def get_ai_devices() -> APIResponse:
    """Получение списка устройств из кэша ИИ"""
    if not ai_assistant:
        raise HTTPException(status_code=503, detail="AI ассистент не инициализирован")
    
    devices = await ai_assistant.get_all_devices()
    return APIResponse(
        success=True,
        message=f"Найдено {len(devices)} устройств",
        data={"devices": [d.model_dump() for d in devices]}
    )


@app.post("/api/ai/refresh", tags=["AI"])
async def refresh_ai_cache() -> APIResponse:
    """Принудительное обновление кэша устройств"""
    if not ai_assistant:
        raise HTTPException(status_code=503, detail="AI ассистент не инициализирован")
    
    count = await ai_assistant.refresh_cache()
    return APIResponse(
        success=True,
        message=f"Кэш обновлён: {count} устройств",
        data={"count": count}
    )


# ============================================================================
# Main Entry Point
# ============================================================================

@app.get("/", tags=["Root"])
async def root() -> dict:
    """Корневой endpoint"""
    return {
        "name": "Умный дом с ИИ",
        "version": "1.0.0",
        "status": "running"
    }


if __name__ == "__main__":
    settings = AppSettings()
    
    uvicorn.run(
        "main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.DEBUG
    )

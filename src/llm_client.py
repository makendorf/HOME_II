"""
Клиент для подключения к LMStudio (Qwen модель)

Модуль для отправки запросов к локальной ИИ-модели через LMStudio API.
Поддерживает JSON режим для структурированных ответов.
"""
import logging
from typing import Optional
import httpx
import json
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from models import AIResponse, DeviceState, LLMConfig

logger = logging.getLogger(__name__)


# Системный промпт для ИИ-ассистента
SYSTEM_PROMPT = """Ты - умный домашний ассистент по имени "Квен". Твоя задача - управлять устройствами умного дома на основе голосовых команд пользователя.

## Твои возможности:
1. Управление освещением (включить/выключить/яркость/цвет)
2. Управление климатом (кондиционер, обогреватель, увлажнитель)
3. Управление шторами и жалюзи
4. Управление бытовой техникой (ТВ, розетки)
5. Ответы на вопросы о состоянии устройств
6. Создание сценариев и автоматизаций

## Правила поведения:
- Отвечай дружелюбно и естественно, как домашний помощник
- Будь краток, но информативен
- Если команда неоднозначна - уточни или предложи вариант
- Учитывай время суток (не включай яркий свет ночью)
- Предлагай альтернативы если устройство недоступно
- Для опасных действий (выключить всё) требуй подтверждения

## Формат ответа:
Ты ДОЛЖЕН отвечать ТОЛЬКО в формате JSON:
{
    "response": "Твой текстовый ответ пользователю",
    "actions": [
        {
            "entity_id": "light.living_room",
            "action": "turn_on",
            "data": {"brightness": 200}
        }
    ],
    "confidence": 0.95,
    "needs_confirmation": false
}

## Важные правила:
- Используй ТОЛЬКО entity_id из списка доступных устройств
- action должен быть одним из: turn_on, turn_off, toggle, set_brightness, set_temperature, set_value
- data должен содержать только допустимые параметры для данного типа устройства
- Если действие не требуется (просто вопрос), оставь actions пустым
- confidence: 1.0 если уверен, 0.5-0.8 если есть сомнения, <0.5 если не понял

## Примеры:

Пользователь: "Включи свет в гостиной"
Ответ:
{
    "response": "Включаю свет в гостиной",
    "actions": [{"entity_id": "light.living_room", "action": "turn_on", "data": {}}],
    "confidence": 1.0,
    "needs_confirmation": false
}

Пользователь: "Сделай потеплее"
Ответ:
{
    "response": "Увеличиваю температуру до 23 градусов",
    "actions": [{"entity_id": "climate.thermostat", "action": "set_temperature", "data": {"temperature": 23}}],
    "confidence": 0.8,
    "needs_confirmation": false
}

Пользователь: "Выключи всё"
Ответ:
{
    "response": "Вы действительно хотите выключить все устройства?",
    "actions": [],
    "confidence": 0.9,
    "needs_confirmation": true
}
"""


class LLMClient:
    """
    Клиент для подключения к LMStudio API
    
    Поддерживает:
    - Отправка запросов к Qwen модели
    - JSON режим для структурированных ответов
    - Автоматические повторные попытки при ошибках
    """

    def __init__(self, config: LLMConfig):
        """
        Инициализация клиента
        
        Args:
            config: Конфигурация подключения к LMStudio
        """
        self.config = config
        self.base_url = config.url.rstrip('/')
        self._client = httpx.AsyncClient(timeout=config.timeout)
        
        logger.info(f"LLMClient инициализирован: {self.base_url}, модель: {config.model}")

    def _build_prompt(self, devices: list[DeviceState], user_command: str, 
                      context: Optional[dict] = None) -> str:
        """
        Построение промпта для ИИ
        
        Args:
            devices: Список текущих состояний устройств
            user_command: Команда пользователя
            context: Дополнительный контекст (время, погода, и т.д.)
            
        Returns:
            str: Сформированный промпт
        """
        # Формируем список устройств в читаемом формате
        devices_info = []
        for device in devices:
            state_ru = self._translate_state(device.state, device.entity_id)
            devices_info.append(f"- {device.entity_id}: {state_ru}")
        
        devices_text = "\n".join(devices_info)
        
        # Добавляем контекст
        context_text = ""
        if context:
            if context.get('time'):
                context_text += f"\nВремя: {context['time']}"
            if context.get('temperature_outdoor'):
                context_text += f"\nТемпература на улице: {context['temperature_outdoor']}°C"
            if context.get('weather'):
                context_text += f"\nПогода: {context['weather']}"
        
        prompt = f"""
## Текущее состояние устройств умного дома:
{devices_text}
{context_text}

## Команда пользователя:
{user_command}

## Твой ответ в формате JSON:
""".strip()
        
        return prompt

    def _translate_state(self, state: str, entity_id: str) -> str:
        """Перевод состояния устройства на русский"""
        state_translations = {
            "on": "включено",
            "off": "выключено",
            "open": "открыто",
            "closed": "закрыто",
            "locked": "заблокировано",
            "unlocked": "разблокировано",
            "cooling": "охлаждение",
            "heating": "нагрев",
            "idle": "ожидание",
            "home": "дома",
            "away": "нет дома",
        }
        
        # Для числовых значений (температура, яркость)
        try:
            value = float(state)
            if 'temperature' in entity_id or 'temp' in entity_id:
                return f"{value}°C"
            elif 'humidity' in entity_id:
                return f"{value}%"
            elif 'brightness' in entity_id or 'light' in entity_id:
                return f"{value}%"
            else:
                return str(value)
        except ValueError:
            pass
        
        return state_translations.get(state.lower(), state)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type(httpx.RequestError),
        reraise=True
    )
    async def generate_response(self, devices: list[DeviceState], user_command: str,
                                context: Optional[dict] = None) -> AIResponse:
        """
        Генерация ответа ИИ
        
        Args:
            devices: Список состояний устройств
            user_command: Команда пользователя
            context: Дополнительный контекст
            
        Returns:
            AIResponse: Ответ от ИИ с действиями
            
        Raises:
            httpx.RequestError: При ошибке запроса
            ValueError: При некорректном ответе от модели
        """
        prompt = self._build_prompt(devices, user_command, context)
        
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "response_format": {"type": "json_object"},
            "stream": False
        }
        
        logger.debug(f"Отправка запроса к ИИ: {user_command[:50]}...")
        
        try:
            response = await self._client.post(
                f"{self.base_url}/v1/chat/completions",
                json=payload
            )
            response.raise_for_status()
            
            result = response.json()
            content = result['choices'][0]['message']['content']
            
            logger.debug(f"Получен ответ от ИИ: {content[:100]}...")
            
            # Парсим JSON ответ
            return self._parse_ai_response(content)
            
        except httpx.RequestError as e:
            logger.error(f"Ошибка запроса к LMStudio: {e}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Ошибка парсинга JSON ответа: {e}")
            # Возвращаем ответ по умолчанию
            return AIResponse(
                response="Извините, произошла ошибка при обработке запроса.",
                actions=[],
                confidence=0.5,
                needs_confirmation=False
            )

    def _parse_ai_response(self, content: str) -> AIResponse:
        """
        Парсинг ответа от ИИ
        
        Args:
            content: JSON строка от модели
            
        Returns:
            AIResponse: Модель ответа
        """
        try:
            # Удаляем возможные markdown обёртки
            content = content.strip()
            if content.startswith('```json'):
                content = content[7:]
            if content.endswith('```'):
                content = content[:-3]
            content = content.strip()
            
            data = json.loads(content)
            
            return AIResponse(
                response=data.get('response', 'Ответ не получен'),
                actions=data.get('actions', []),
                confidence=data.get('confidence', 1.0),
                needs_confirmation=data.get('needs_confirmation', False)
            )
        except json.JSONDecodeError as e:
            logger.error(f"Ошибка парсинга JSON: {e}")
            # Возвращаем ответ по умолчанию
            return AIResponse(
                response="Извините, я не понял ваш запрос.",
                actions=[],
                confidence=0.3,
                needs_confirmation=False
            )

    async def chat(self, messages: list[dict], **kwargs) -> str:
        """
        Простой чат без JSON режима
        
        Args:
            messages: Список сообщений в формате [{"role": "user", "content": "..."}]
            **kwargs: Дополнительные параметры
            
        Returns:
            str: Текстовый ответ
        """
        payload = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": kwargs.get('max_tokens', self.config.max_tokens),
            "temperature": kwargs.get('temperature', self.config.temperature),
            "stream": False
        }
        
        response = await self._client.post(
            f"{self.base_url}/v1/chat/completions",
            json=payload
        )
        response.raise_for_status()
        
        result = response.json()
        return result['choices'][0]['message']['content']

    async def health_check(self) -> bool:
        """
        Проверка доступности LMStudio
        
        Returns:
            bool: True если сервис доступен
        """
        try:
            response = await self._client.get(f"{self.base_url}/v1/models")
            return response.status_code == 200
        except Exception as e:
            logger.error(f"LMStudio недоступен: {e}")
            return False

    async def get_available_models(self) -> list[str]:
        """
        Получение списка доступных моделей
        
        Returns:
            list[str]: Список названий моделей
        """
        try:
            response = await self._client.get(f"{self.base_url}/v1/models")
            response.raise_for_status()
            data = response.json()
            return [model['id'] for model in data.get('data', [])]
        except Exception as e:
            logger.error(f"Ошибка получения списка моделей: {e}")
            return []

    async def close(self) -> None:
        """Закрытие клиента"""
        await self._client.aclose()
        logger.info("LLMClient закрыт")

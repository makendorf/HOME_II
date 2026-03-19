"""
Интеграция с Home Assistant

Модуль для подключения к Home Assistant через REST API и WebSocket.
Получение состояний устройств и отправка команд управления.
"""
import logging
from typing import Optional
from datetime import datetime
import httpx
import websockets
import json
import asyncio
from tenacity import retry, stop_after_attempt, wait_exponential

from models import DeviceState, DeviceAction, HAConfig, DeviceAttribute

logger = logging.getLogger(__name__)


class HAConnector:
    """
    Коннектор для подключения к Home Assistant
    
    Поддерживает:
    - REST API для получения состояний и отправки команд
    - WebSocket для подписки на изменения в реальном времени
    """

    def __init__(self, config: HAConfig):
        """
        Инициализация коннектора
        
        Args:
            config: Конфигурация подключения к HA
        """
        self.config = config
        self.base_url = config.url.rstrip('/')
        self.token = config.token
        self.ws_url = self._get_ws_url()
        
        self._headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        self._ws = None
        self._ws_connected = False
        
        logger.info(f"HAConnector инициализирован: {self.base_url}")

    def _get_ws_url(self) -> str:
        """Получение WebSocket URL из HTTP URL"""
        url = self.config.url.replace("http://", "ws://").replace("https://", "wss://")
        return url.rstrip('/')

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def get_states(self) -> list[DeviceState]:
        """
        Получение состояний всех устройств
        
        Returns:
            Список состояний устройств
            
        Raises:
            httpx.HTTPError: При ошибке запроса к HA
        """
        url = f"{self.base_url}/api/states"
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=self._headers, timeout=10)
            response.raise_for_status()
            
            states = response.json()
            devices = []
            
            for state in states:
                try:
                    device = self._parse_device_state(state)
                    devices.append(device)
                except Exception as e:
                    logger.warning(f"Ошибка парсинга устройства {state.get('entity_id')}: {e}")
                    continue
            
            logger.debug(f"Получено {len(devices)} устройств")
            return devices

    def _parse_device_state(self, state: dict) -> DeviceState:
        """
        Парсинг состояния устройства из формата HA
        
        Args:
            state: Словарь состояния из HA API
            
        Returns:
            DeviceState: Модель состояния устройства
        """
        attributes = state.get('attributes', {})
        
        # Извлекаем поддерживаемые функции
        supported_features = attributes.pop('supported_features', None)
        if isinstance(supported_features, int):
            # Преобразуем битовую маску в список (опционально)
            supported_features = [supported_features]
        
        # Создаем атрибуты устройства
        device_attr = DeviceAttribute(
            friendly_name=attributes.get('friendly_name', state.get('entity_id')),
            unit_of_measurement=attributes.get('unit_of_measurement'),
            device_class=attributes.get('device_class'),
            icon=attributes.get('icon'),
            supported_features=supported_features,
            extra={k: v for k, v in attributes.items() 
                   if k not in ['friendly_name', 'unit_of_measurement', 'device_class', 'icon']}
        )
        
        return DeviceState(
            entity_id=state['entity_id'],
            state=state['state'],
            attributes=device_attr,
            last_changed=datetime.fromisoformat(state['last_changed'].replace('Z', '+00:00')),
            last_updated=datetime.fromisoformat(state['last_updated'].replace('Z', '+00:00')),
            context=state.get('context', {})
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def execute_action(self, action: DeviceAction) -> bool:
        """
        Выполнение действия над устройством
        
        Args:
            action: Действие для выполнения
            
        Returns:
            bool: True если успешно
            
        Raises:
            httpx.HTTPError: При ошибке выполнения
        """
        # Разбираем entity_id для определения домена и сервиса
        parts = action.entity_id.split('.')
        if len(parts) != 2:
            raise ValueError(f"Неверный формат entity_id: {action.entity_id}")
        
        domain = parts[0]
        service = action.action
        
        url = f"{self.base_url}/api/services/{domain}/{service}"
        
        payload = {
            "entity_id": action.entity_id,
            **action.data
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=self._headers, json=payload, timeout=10)
            response.raise_for_status()
            
            logger.info(f"Выполнено действие: {action.entity_id}.{action.action}")
            return True

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def get_entity_state(self, entity_id: str) -> Optional[DeviceState]:
        """
        Получение состояния конкретной сущности
        
        Args:
            entity_id: ID сущности (например, light.living_room)
            
        Returns:
            DeviceState или None если не найдено
        """
        url = f"{self.base_url}/api/states/{entity_id}"
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=self._headers, timeout=10)
            
            if response.status_code == 404:
                return None
            
            response.raise_for_status()
            state = response.json()
            return self._parse_device_state(state)

    async def connect_websocket(self) -> bool:
        """
        Подключение к WebSocket для получения событий в реальном времени
        
        Returns:
            bool: True если подключение успешно
        """
        try:
            self._ws = await websockets.connect(
                f"{self.ws_url}/api/websocket",
                close_timeout=5
            )
            
            # Аутентификация
            auth_msg = {
                "type": "auth",
                "access_token": self.token
            }
            await self._ws.send(json.dumps(auth_msg))
            
            response = await self._ws.recv()
            auth_response = json.loads(response)
            
            if auth_response.get('type') == 'auth_ok':
                self._ws_connected = True
                logger.info("WebSocket подключение к HA успешно")
                return True
            else:
                logger.error(f"Ошибка аутентификации WebSocket: {auth_response}")
                return False
                
        except Exception as e:
            logger.error(f"Ошибка подключения WebSocket: {e}")
            return False

    async def subscribe_events(self, event_type: Optional[str] = None) -> None:
        """
        Подписка на события HA
        
        Args:
            event_type: Тип события (None для всех событий)
        """
        if not self._ws_connected:
            raise RuntimeError("WebSocket не подключен")
        
        subscribe_msg = {
            "id": 1,
            "type": "subscribe_events"
        }
        
        if event_type:
            subscribe_msg["event_type"] = event_type
        
        await self._ws.send(json.dumps(subscribe_msg))
        logger.info(f"Подписка на события: {event_type or 'все'}")

    async def listen_events(self, callback) -> None:
        """
        Прослушивание событий WebSocket
        
        Args:
            callback: Функция обратного вызова для обработки событий
        """
        if not self._ws_connected:
            raise RuntimeError("WebSocket не подключен")
        
        try:
            async for message in self._ws:
                event = json.loads(message)
                if event.get('type') == 'event':
                    await callback(event['event'])
        except websockets.exceptions.ConnectionClosed:
            self._ws_connected = False
            logger.warning("WebSocket соединение закрыто")

    async def disconnect_websocket(self) -> None:
        """Отключение от WebSocket"""
        if self._ws:
            await self._ws.close()
            self._ws_connected = False
            logger.info("WebSocket отключен")

    async def get_available_services(self) -> list[dict]:
        """
        Получение списка доступных сервисов
        
        Returns:
            Список доступных сервисов
        """
        url = f"{self.base_url}/api/services"
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=self._headers, timeout=10)
            response.raise_for_status()
            return response.json()

    async def call_service(self, domain: str, service: str, data: dict) -> bool:
        """
        Вызов произвольного сервиса HA
        
        Args:
            domain: Домен сервиса (например, 'light')
            service: Название сервиса (например, 'turn_on')
            data: Данные для сервиса
            
        Returns:
            bool: True если успешно
        """
        url = f"{self.base_url}/api/services/{domain}/{service}"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=self._headers, json=data, timeout=10)
            response.raise_for_status()
            return True

    async def health_check(self) -> bool:
        """
        Проверка доступности HA
        
        Returns:
            bool: True если HA доступен
        """
        url = f"{self.base_url}/api/"
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=self._headers, timeout=5)
                return response.status_code == 200
        except Exception as e:
            logger.error(f"HA недоступен: {e}")
            return False

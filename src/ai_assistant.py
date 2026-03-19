"""
ИИ-ассистент для умного дома

Основной модуль, координирующий работу с HA и LLM для принятия решений.
"""
import logging
from datetime import datetime
from typing import Optional

from models import AIResponse, DeviceState, DeviceAction
from ha_connector import HAConnector
from llm_client import LLMClient

logger = logging.getLogger(__name__)


class AIAssistant:
    """
    ИИ-ассистент для управления умным домом
    
    Координирует получение данных от HA, отправку запросов к ИИ
    и выполнение управляющих действий.
    """

    def __init__(self, ha_connector: HAConnector, llm_client: LLMClient):
        """
        Инициализация ассистента
        
        Args:
            ha_connector: Коннектор к Home Assistant
            llm_client: Клиент к LMStudio
        """
        self.ha = ha_connector
        self.llm = llm_client
        
        self._device_cache: list[DeviceState] = []
        self._last_update: Optional[datetime] = None
        
        logger.info("AIAssistant инициализирован")

    async def get_context(self) -> dict:
        """
        Получение текущего контекста (время, погода, и т.д.)
        
        Returns:
            dict: Словарь с контекстной информацией
        """
        now = datetime.now()
        
        # Определяем время суток
        hour = now.hour
        if 6 <= hour < 12:
            time_of_day = "утро"
        elif 12 <= hour < 18:
            time_of_day = "день"
        elif 18 <= hour < 23:
            time_of_day = "вечер"
        else:
            time_of_day = "ночь"
        
        context = {
            "time": now.strftime("%H:%M"),
            "date": now.strftime("%d.%m.%Y"),
            "time_of_day": time_of_day,
            "hour": hour,
        }
        
        # Пытаемся получить температуру на улице (если есть датчик)
        try:
            outdoor_sensor = await self.ha.get_entity_state("sensor.outdoor_temperature")
            if outdoor_sensor:
                try:
                    context["temperature_outdoor"] = float(outdoor_sensor.state)
                except ValueError:
                    pass
        except Exception:
            pass
        
        # Пытаемся получить погоду
        try:
            weather = await self.ha.get_entity_state("weather.home")
            if weather:
                context["weather"] = weather.state
        except Exception:
            pass
        
        return context

    async def process_command(self, user_command: str, 
                              use_cache: bool = False) -> AIResponse:
        """
        Обработка голосовой команды пользователя
        
        Args:
            user_command: Текстовая команда от пользователя
            use_cache: Использовать кэш устройств вместо обновления
            
        Returns:
            AIResponse: Ответ от ИИ с действиями
        """
        logger.info(f"Обработка команды: {user_command}")
        
        # Получаем состояния устройств
        if use_cache and self._device_cache:
            devices = self._device_cache
            logger.debug("Используем кэш устройств")
        else:
            devices = await self.ha.get_states()
            self._device_cache = devices
            self._last_update = datetime.now()
            logger.debug(f"Получено {len(devices)} устройств")
        
        # Получаем контекст
        context = await self.get_context()
        
        # Отправляем запрос к ИИ
        response = await self.llm.generate_response(devices, user_command, context)
        
        logger.info(f"Ответ ИИ: {response.response[:100]}...")
        logger.debug(f"Действия: {len(response.actions)}")
        
        return response

    async def execute_actions(self, actions: list[DeviceAction]) -> list[dict]:
        """
        Выполнение списка действий
        
        Args:
            actions: Список действий для выполнения
            
        Returns:
            list[dict]: Результаты выполнения каждого действия
        """
        results = []
        
        for action in actions:
            result = {
                "entity_id": action.entity_id,
                "action": action.action,
                "success": False,
                "error": None
            }
            
            try:
                # Валидация действия
                if not await self._validate_action(action):
                    result["error"] = "Действие не прошло валидацию"
                    results.append(result)
                    continue
                
                # Выполнение действия
                success = await self.ha.execute_action(action)
                result["success"] = success
                
                if success:
                    logger.info(f"Выполнено: {action.entity_id}.{action.action}")
                else:
                    result["error"] = "HA вернул False"
                    
            except Exception as e:
                result["error"] = str(e)
                logger.error(f"Ошибка выполнения действия {action.entity_id}: {e}")
            
            results.append(result)
        
        # Обновляем кэш после выполнения действий
        if actions:
            self._device_cache = await self.ha.get_states()
            self._last_update = datetime.now()
        
        return results

    async def _validate_action(self, action: DeviceAction) -> bool:
        """
        Валидация действия перед выполнением
        
        Args:
            action: Действие для валидации
            
        Returns:
            bool: True если действие допустимо
        """
        # Проверка entity_id
        if not action.entity_id or '.' not in action.entity_id:
            logger.warning(f"Неверный entity_id: {action.entity_id}")
            return False
        
        # Проверка действия
        valid_actions = [
            'turn_on', 'turn_off', 'toggle',
            'set_brightness', 'set_color_temp', 'set_color',
            'set_temperature', 'set_humidity', 'set_fan_mode', 'set_hvac_mode',
            'open_cover', 'close_cover', 'stop_cover', 'set_cover_position',
            'set_value', 'select_option',
            'play', 'pause', 'stop', 'volume_set', 'volume_up', 'volume_down',
            'lock', 'unlock'
        ]
        
        if action.action not in valid_actions:
            logger.warning(f"Недопустимое действие: {action.action}")
            return False
        
        # Проверка данных
        if action.data:
            # Проверка brightness (0-255)
            if 'brightness' in action.data:
                brightness = action.data['brightness']
                if not isinstance(brightness, (int, float)) or brightness < 0 or brightness > 255:
                    logger.warning(f"Неверная яркость: {brightness}")
                    return False
            
            # Проверка температуры
            if 'temperature' in action.data:
                temp = action.data['temperature']
                if not isinstance(temp, (int, float)) or temp < 10 or temp > 35:
                    logger.warning(f"Неверная температура: {temp}")
                    return False
        
        return True

    async def get_device_status(self, entity_id: str) -> Optional[DeviceState]:
        """
        Получение статуса конкретного устройства
        
        Args:
            entity_id: ID устройства
            
        Returns:
            DeviceState или None
        """
        # Сначала ищем в кэше
        for device in self._device_cache:
            if device.entity_id == entity_id:
                return device
        
        # Если не найдено, запрашиваем напрямую
        try:
            device = await self.ha.get_entity_state(entity_id)
            return device
        except Exception as e:
            logger.error(f"Ошибка получения статуса {entity_id}: {e}")
            return None

    async def get_all_devices(self, refresh: bool = False) -> list[DeviceState]:
        """
        Получение списка всех устройств
        
        Args:
            refresh: Принудительно обновить кэш
            
        Returns:
            list[DeviceState]: Список устройств
        """
        if refresh or not self._device_cache:
            self._device_cache = await self.ha.get_states()
            self._last_update = datetime.now()
        
        return self._device_cache

    async def find_devices_by_name(self, name_pattern: str) -> list[DeviceState]:
        """
        Поиск устройств по имени
        
        Args:
            name_pattern: Шаблон имени (частичное совпадение)
            
        Returns:
            list[DeviceState]: Найденные устройства
        """
        devices = await self.get_all_devices()
        pattern_lower = name_pattern.lower()
        
        found = []
        for device in devices:
            friendly_name = device.attributes.friendly_name.lower()
            entity_id_lower = device.entity_id.lower()
            
            if pattern_lower in friendly_name or pattern_lower in entity_id_lower:
                found.append(device)
        
        return found

    def get_cache_age(self) -> Optional[float]:
        """
        Получение возраста кэша в секундах
        
        Returns:
            float: Возраст кэша или None если кэш пуст
        """
        if self._last_update is None:
            return None
        
        return (datetime.now() - self._last_update).total_seconds()

    async def refresh_cache(self) -> int:
        """
        Принудительное обновление кэша
        
        Returns:
            int: Количество устройств в кэше
        """
        self._device_cache = await self.ha.get_states()
        self._last_update = datetime.now()
        logger.info(f"Кэш обновлён: {len(self._device_cache)} устройств")
        return len(self._device_cache)

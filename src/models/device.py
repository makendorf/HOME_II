"""
Модели данных для проекта умного дома
"""
from pydantic import BaseModel, Field
from typing import Optional, Any
from datetime import datetime


class DeviceAttribute(BaseModel):
    """Атрибуты устройства"""
    friendly_name: str = Field(..., description="Отображаемое имя устройства")
    unit_of_measurement: Optional[str] = Field(None, description="Единица измерения")
    device_class: Optional[str] = Field(None, description="Класс устройства")
    icon: Optional[str] = Field(None, description="Иконка устройства")
    supported_features: Optional[list[str]] = Field(None, description="Поддерживаемые функции")
    extra: dict[str, Any] = Field(default_factory=dict, description="Дополнительные атрибуты")


class DeviceState(BaseModel):
    """Состояние устройства Home Assistant"""
    entity_id: str = Field(..., description="ID сущности в HA")
    state: str = Field(..., description="Текущее состояние")
    attributes: DeviceAttribute = Field(..., description="Атрибуты устройства")
    last_changed: datetime = Field(..., description="Время последнего изменения")
    last_updated: datetime = Field(..., description="Время последнего обновления")
    context: dict[str, Any] = Field(default_factory=dict, description="Контекст изменения")

    class Config:
        json_schema_extra = {
            "example": {
                "entity_id": "light.living_room",
                "state": "on",
                "attributes": {
                    "friendly_name": "Свет в гостиной",
                    "brightness": 200,
                    "supported_features": ["brightness", "color_temp"]
                },
                "last_changed": "2024-01-01T12:00:00Z",
                "last_updated": "2024-01-01T12:00:00Z"
            }
        }


class DeviceAction(BaseModel):
    """Действие для устройства"""
    entity_id: str = Field(..., description="ID сущности в HA")
    action: str = Field(..., description="Действие (turn_on, turn_off, set_value, etc.)")
    data: dict[str, Any] = Field(default_factory=dict, description="Параметры действия")

    class Config:
        json_schema_extra = {
            "example": {
                "entity_id": "light.living_room",
                "action": "turn_on",
                "data": {
                    "brightness": 200,
                    "transition": 1
                }
            }
        }


class AIResponse(BaseModel):
    """Ответ от ИИ-модели"""
    response: str = Field(..., description="Текстовый ответ пользователю")
    actions: list[DeviceAction] = Field(default_factory=list, description="Список действий для выполнения")
    confidence: float = Field(default=1.0, ge=0, le=1, description="Уверенность в ответе")
    needs_confirmation: bool = Field(default=False, description="Требуется ли подтверждение")

    class Config:
        json_schema_extra = {
            "example": {
                "response": "Включаю свет в гостиной. Яркость установлена на 80%",
                "actions": [
                    {
                        "entity_id": "light.living_room",
                        "action": "turn_on",
                        "data": {"brightness": 200}
                    }
                ],
                "confidence": 0.95,
                "needs_confirmation": False
            }
        }


class HAConfig(BaseModel):
    """Конфигурация подключения к Home Assistant"""
    url: str = Field(..., description="URL Home Assistant")
    token: str = Field(..., description="Long-lived access token")
    ssl: bool = Field(default=False, description="Использовать SSL")
    verify_ssl: bool = Field(default=True, description="Проверять SSL сертификат")
    ws_port: int = Field(default=8123, description="Порт WebSocket")
    http_port: int = Field(default=8123, description="Порт HTTP")


class LLMConfig(BaseModel):
    """Конфигурация подключения к LMStudio"""
    url: str = Field(default="http://localhost:1234", description="URL LMStudio сервера")
    model: str = Field(default="qwen-2.5-7b", description="Название модели")
    max_tokens: int = Field(default=1024, ge=100, le=8192, description="Максимальное количество токенов")
    temperature: float = Field(default=0.7, ge=0, le=2, description="Температура генерации")
    timeout: int = Field(default=30, ge=5, le=120, description="Таймаут запроса в секундах")
    retry_count: int = Field(default=3, ge=1, le=10, description="Количество попыток при ошибке")


class YandexConfig(BaseModel):
    """Конфигурация Яндекс Станции"""
    webhook_path: str = Field(default="/api/yandex/webhook", description="Путь webhook")
    session_timeout: int = Field(default=300, description="Таймаут сессии в секундах")
    enable_logging: bool = Field(default=True, description="Включить логирование запросов")

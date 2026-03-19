"""
Модели ответов API
"""
from pydantic import BaseModel, Field
from typing import Optional
from .device import DeviceState, DeviceAction, AIResponse


class APIResponse(BaseModel):
    """Базовый ответ API"""
    success: bool = Field(..., description="Статус выполнения")
    message: str = Field(..., description="Сообщение")
    data: Optional[dict] = Field(None, description="Данные ответа")


class DevicesResponse(APIResponse):
    """Ответ со списком устройств"""
    devices: list[DeviceState] = Field(default_factory=list, description="Список устройств")


class ActionResponse(APIResponse):
    """Ответ после выполнения действия"""
    action: Optional[DeviceAction] = Field(None, description="Выполненное действие")
    result: Optional[str] = Field(None, description="Результат выполнения")


class YandexRequest(BaseModel):
    """Запрос от Яндекс Станции"""
    meta: dict = Field(..., description="Метаданные запроса")
    request: dict = Field(..., description="Данные запроса")
    session: dict = Field(..., description="Данные сессии")
    version: str = Field(..., description="Версия API")


class YandexResponse(BaseModel):
    """Ответ для Яндекс Станции"""
    version: str = Field(default="1.0", description="Версия API")
    session: dict = Field(default_factory=dict, description="Данные сессии")
    response: dict = Field(..., description="Ответ навыка")

    class Config:
        json_schema_extra = {
            "example": {
                "version": "1.0",
                "session": {},
                "response": {
                    "text": "Включаю свет в гостиной",
                    "end_session": False
                }
            }
        }


class HADataPayload(BaseModel):
    """Получение данных от HA"""
    devices: list[DeviceState] = Field(..., description="Список устройств и их состояния")
    timestamp: str = Field(..., description="Время отправки данных")

"""
Тесты для AI Assistant
"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime
from models import DeviceState, DeviceAttribute, DeviceAction, AIResponse


class TestAIAssistant:
    """Тесты для AIAssistant"""

    @pytest.fixture
    def mock_ha_connector(self):
        """Моковый HA коннектор"""
        mock = AsyncMock()
        mock.get_states = AsyncMock(return_value=[
            DeviceState(
                entity_id="light.living_room",
                state="off",
                attributes=DeviceAttribute(friendly_name="Свет в гостиной"),
                last_changed=datetime.now(),
                last_updated=datetime.now()
            )
        ])
        mock.execute_action = AsyncMock(return_value=True)
        mock.get_entity_state = AsyncMock(return_value=None)
        return mock

    @pytest.fixture
    def mock_llm_client(self):
        """Моковый LLM клиент"""
        mock = AsyncMock()
        mock.generate_response = AsyncMock(return_value=AIResponse(
            response="Включаю свет в гостиной",
            actions=[
                DeviceAction(
                    entity_id="light.living_room",
                    action="turn_on",
                    data={}
                )
            ],
            confidence=0.95,
            needs_confirmation=False
        ))
        return mock

    @pytest.fixture
    def ai_assistant(self, mock_ha_connector, mock_llm_client):
        """Ассистент для тестов"""
        from ai_assistant import AIAssistant
        return AIAssistant(mock_ha_connector, mock_llm_client)

    @pytest.mark.asyncio
    async def test_init(self, ai_assistant, mock_ha_connector, mock_llm_client):
        """Тест инициализации"""
        assert ai_assistant.ha == mock_ha_connector
        assert ai_assistant.llm == mock_llm_client
        assert ai_assistant._device_cache == []

    @pytest.mark.asyncio
    async def test_get_context(self, ai_assistant):
        """Тест получения контекста"""
        context = await ai_assistant.get_context()

        assert "time" in context
        assert "date" in context
        assert "time_of_day" in context
        assert "hour" in context
        assert context["time_of_day"] in ["утро", "день", "вечер", "ночь"]

    @pytest.mark.asyncio
    async def test_process_command(self, ai_assistant, mock_llm_client):
        """Тест обработки команды"""
        response = await ai_assistant.process_command("Включи свет в гостиной")

        assert response.response == "Включаю свет в гостиной"
        assert len(response.actions) == 1
        mock_llm_client.generate_response.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_command_with_cache(self, ai_assistant, mock_llm_client):
        """Тест обработки команды с использованием кэша"""
        # Заполняем кэш
        ai_assistant._device_cache = [
            DeviceState(
                entity_id="light.living_room",
                state="off",
                attributes=DeviceAttribute(friendly_name="Свет в гостиной"),
                last_changed=datetime.now(),
                last_updated=datetime.now()
            )
        ]

        response = await ai_assistant.process_command(
            "Включи свет в гостиной",
            use_cache=True
        )

        assert response.response == "Включаю свет в гостиной"

    @pytest.mark.asyncio
    async def test_execute_actions(self, ai_assistant, mock_ha_connector):
        """Тест выполнения действий"""
        actions = [
            DeviceAction(
                entity_id="light.living_room",
                action="turn_on",
                data={}
            )
        ]

        results = await ai_assistant.execute_actions(actions)

        assert len(results) == 1
        assert results[0]["success"] is True
        assert results[0]["entity_id"] == "light.living_room"
        mock_ha_connector.execute_action.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_actions_multiple(self, ai_assistant, mock_ha_connector):
        """Тест выполнения нескольких действий"""
        actions = [
            DeviceAction(entity_id="light.living_room", action="turn_on", data={}),
            DeviceAction(entity_id="light.bedroom", action="turn_off", data={})
        ]

        results = await ai_assistant.execute_actions(actions)

        assert len(results) == 2
        assert all(r["success"] is True for r in results)

    @pytest.mark.asyncio
    async def test_execute_actions_failure(self, ai_assistant, mock_ha_connector):
        """Тест выполнения действия с ошибкой"""
        mock_ha_connector.execute_action = AsyncMock(side_effect=Exception("Test error"))

        actions = [
            DeviceAction(entity_id="light.living_room", action="turn_on", data={})
        ]

        results = await ai_assistant.execute_actions(actions)

        assert len(results) == 1
        assert results[0]["success"] is False
        assert results[0]["error"] == "Test error"

    @pytest.mark.asyncio
    async def test_validate_action_valid(self, ai_assistant):
        """Тест валидации корректного действия"""
        action = DeviceAction(
            entity_id="light.living_room",
            action="turn_on",
            data={"brightness": 200}
        )

        result = await ai_assistant._validate_action(action)
        assert result is True

    @pytest.mark.asyncio
    async def test_validate_action_invalid_entity(self, ai_assistant):
        """Тест валидации неверного entity_id"""
        action = DeviceAction(
            entity_id="invalid_entity",
            action="turn_on",
            data={}
        )

        result = await ai_assistant._validate_action(action)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_action_invalid_action(self, ai_assistant):
        """Тест валидации недопустимого действия"""
        action = DeviceAction(
            entity_id="light.living_room",
            action="invalid_action",
            data={}
        )

        result = await ai_assistant._validate_action(action)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_action_invalid_brightness(self, ai_assistant):
        """Тест валидации неверной яркости"""
        action = DeviceAction(
            entity_id="light.living_room",
            action="turn_on",
            data={"brightness": 300}  # > 255
        )

        result = await ai_assistant._validate_action(action)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_action_invalid_temperature(self, ai_assistant):
        """Тест валидации неверной температуры"""
        action = DeviceAction(
            entity_id="climate.thermostat",
            action="set_temperature",
            data={"temperature": 50}  # > 35
        )

        result = await ai_assistant._validate_action(action)
        assert result is False

    @pytest.mark.asyncio
    async def test_get_all_devices(self, ai_assistant, mock_ha_connector):
        """Тест получения всех устройств"""
        devices = await ai_assistant.get_all_devices(refresh=True)

        assert len(devices) == 1
        assert devices[0].entity_id == "light.living_room"
        mock_ha_connector.get_states.assert_called_once()

    @pytest.mark.asyncio
    async def test_refresh_cache(self, ai_assistant, mock_ha_connector):
        """Тест обновления кэша"""
        count = await ai_assistant.refresh_cache()

        assert count == 1
        assert len(ai_assistant._device_cache) == 1
        assert ai_assistant._last_update is not None

    def test_get_cache_age_empty(self, ai_assistant):
        """Тест возраста пустого кэша"""
        assert ai_assistant.get_cache_age() is None

    @pytest.mark.asyncio
    async def test_get_cache_age(self, ai_assistant):
        """Тест возраста кэша"""
        await ai_assistant.refresh_cache()
        age = ai_assistant.get_cache_age()

        assert age is not None
        assert age >= 0
        assert age < 1  # Менее секунда после обновления

"""
Тесты для HA Connector
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from models import HAConfig, DeviceState, DeviceAction


class TestHAConnector:
    """Тесты для HAConnector"""

    @pytest.fixture
    def ha_config(self):
        """Конфигурация для тестов"""
        return HAConfig(
            url="http://localhost:8123",
            token="test_token"
        )

    @pytest.fixture
    def ha_connector(self, ha_config):
        """Коннектор для тестов"""
        from ha_connector import HAConnector
        return HAConnector(ha_config)

    def test_init(self, ha_connector, ha_config):
        """Тест инициализации"""
        assert ha_connector.config == ha_config
        assert ha_connector.base_url == "http://localhost:8123"
        assert ha_connector.token == "test_token"

    @pytest.mark.asyncio
    async def test_get_states(self, ha_connector):
        """Тест получения состояний устройств"""
        mock_response = MagicMock()
        mock_response.json.return_value = [
            {
                "entity_id": "light.living_room",
                "state": "on",
                "attributes": {"friendly_name": "Свет в гостиной"},
                "last_changed": "2024-01-01T12:00:00Z",
                "last_updated": "2024-01-01T12:00:00Z",
                "context": {}
            }
        ]
        mock_response.raise_for_status = MagicMock()

        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get.return_value = mock_response
            states = await ha_connector.get_states()

            assert len(states) == 1
            assert states[0].entity_id == "light.living_room"
            assert states[0].state == "on"

    @pytest.mark.asyncio
    async def test_execute_action(self, ha_connector):
        """Тест выполнения действия"""
        action = DeviceAction(
            entity_id="light.living_room",
            action="turn_on",
            data={"brightness": 200}
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()

        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.post.return_value = mock_response
            result = await ha_connector.execute_action(action)

            assert result is True

    def test_parse_device_state(self, ha_connector):
        """Тест парсинга состояния устройства"""
        state_data = {
            "entity_id": "light.bedroom",
            "state": "off",
            "attributes": {
                "friendly_name": "Свет в спальне",
                "brightness": 150,
                "supported_features": 1
            },
            "last_changed": "2024-01-01T12:00:00Z",
            "last_updated": "2024-01-01T12:00:00Z",
            "context": {}
        }

        device = ha_connector._parse_device_state(state_data)

        assert device.entity_id == "light.bedroom"
        assert device.state == "off"
        assert device.attributes.friendly_name == "Свет в спальне"

    @pytest.mark.asyncio
    async def test_health_check_success(self, ha_connector):
        """Тест проверки доступности HA"""
        mock_response = MagicMock()
        mock_response.status_code = 200

        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get.return_value = mock_response
            result = await ha_connector.health_check()

            assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self, ha_connector):
        """Тест проверки недоступности HA"""
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get.side_effect = Exception("Connection error")
            result = await ha_connector.health_check()

            assert result is False

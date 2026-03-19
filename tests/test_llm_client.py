"""
Тесты для LLM Client
"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from models import LLMConfig, DeviceState, DeviceAttribute


class TestLLMClient:
    """Тесты для LLMClient"""

    @pytest.fixture
    def llm_config(self):
        """Конфигурация для тестов"""
        return LLMConfig(
            url="http://localhost:1234",
            model="qwen-2.5-7b",
            max_tokens=512,
            temperature=0.7
        )

    @pytest.fixture
    def llm_client(self, llm_config):
        """Клиент для тестов"""
        from llm_client import LLMClient
        return LLMClient(llm_config)

    @pytest.fixture
    def sample_devices(self):
        """Пример списка устройств"""
        return [
            DeviceState(
                entity_id="light.living_room",
                state="off",
                attributes=DeviceAttribute(friendly_name="Свет в гостиной"),
                last_changed="2024-01-01T12:00:00Z",
                last_updated="2024-01-01T12:00:00Z"
            ),
            DeviceState(
                entity_id="climate.thermostat",
                state="22",
                attributes=DeviceAttribute(friendly_name="Термостат"),
                last_changed="2024-01-01T12:00:00Z",
                last_updated="2024-01-01T12:00:00Z"
            )
        ]

    def test_init(self, llm_client, llm_config):
        """Тест инициализации"""
        assert llm_client.config == llm_config
        assert llm_client.base_url == "http://localhost:1234"

    def test_build_prompt(self, llm_client, sample_devices):
        """Тест построения промпта"""
        prompt = llm_client._build_prompt(
            devices=sample_devices,
            user_command="Включи свет в гостиной",
            context={"time": "12:00"}
        )

        assert "light.living_room" in prompt
        assert "climate.thermostat" in prompt
        assert "Включи свет в гостиной" in prompt
        assert "12:00" in prompt

    def test_translate_state(self, llm_client):
        """Тест перевода состояний"""
        assert llm_client._translate_state("on", "light.test") == "включено"
        assert llm_client._translate_state("off", "light.test") == "выключено"
        assert llm_client._translate_state("22", "sensor.temperature") == "22°C"
        assert llm_client._translate_state("unknown", "sensor.test") == "unknown"

    def test_parse_ai_response_valid(self, llm_client):
        """Тест парсинга валидного JSON ответа"""
        json_content = '''
        {
            "response": "Включаю свет в гостиной",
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
        '''

        response = llm_client._parse_ai_response(json_content)

        assert response.response == "Включаю свет в гостиной"
        assert len(response.actions) == 1
        assert response.actions[0].entity_id == "light.living_room"
        assert response.confidence == 0.95
        assert response.needs_confirmation is False

    def test_parse_ai_response_with_markdown(self, llm_client):
        """Тест парсинга ответа с markdown обёрткой"""
        json_content = '''```json
        {
            "response": "Включаю свет",
            "actions": [],
            "confidence": 1.0,
            "needs_confirmation": false
        }
        ```'''

        response = llm_client._parse_ai_response(json_content)

        assert response.response == "Включаю свет"

    def test_parse_ai_response_invalid(self, llm_client):
        """Тест парсинга невалидного JSON"""
        invalid_json = "Это не JSON"

        response = llm_client._parse_ai_response(invalid_json)

        assert "не понял" in response.response.lower()
        assert response.confidence == 0.3

    def test_parse_ai_response_empty(self, llm_client):
        """Тест парсинга пустого ответа"""
        response = llm_client._parse_ai_response("{}")

        assert response.response == "Ответ не получен"
        assert response.actions == []

    @pytest.mark.asyncio
    async def test_health_check_success(self, llm_client):
        """Тест проверки доступности LMStudio"""
        mock_response = MagicMock()
        mock_response.status_code = 200

        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get.return_value = mock_response
            result = await llm_client.health_check()

            assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self, llm_client):
        """Тест проверки недоступности LMStudio"""
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get.side_effect = Exception("Connection error")
            result = await llm_client.health_check()

            assert result is False

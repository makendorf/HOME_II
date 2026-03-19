"""
Тесты для Yandex Handler
"""
import pytest
from unittest.mock import MagicMock
from models import AIResponse, DeviceAction
from yandex_handler import YandexHandler, SessionManager


class TestSessionManager:
    """Тесты для SessionManager"""

    @pytest.fixture
    def session_manager(self):
        """Менеджер сессий для тестов"""
        return SessionManager(timeout=300)

    def test_create_session(self, session_manager):
        """Тест создания сессии"""
        session = session_manager.create_session("test_session_id")

        assert session['id'] == "test_session_id"
        assert 'created_at' in session
        assert 'last_activity' in session
        assert session['context'] == {}
        assert session['history'] == []

    def test_get_session_exists(self, session_manager):
        """Тест получения существующей сессии"""
        session_manager.create_session("test_session_id")
        session = session_manager.get_session("test_session_id")

        assert session is not None
        assert session['id'] == "test_session_id"

    def test_get_session_not_exists(self, session_manager):
        """Тест получения несуществующей сессии"""
        session = session_manager.get_session("nonexistent_id")

        assert session is None

    def test_update_session(self, session_manager):
        """Тест обновления сессии"""
        session_manager.create_session("test_session_id")
        session_manager.update_session("test_session_id", {"key": "value"})

        session = session_manager.get_session("test_session_id")
        assert session['key'] == "value"

    def test_add_to_history(self, session_manager):
        """Тест добавления в историю"""
        session_manager.create_session("test_session_id")
        session_manager.add_to_history("test_session_id", "request", "response")

        session = session_manager.get_session("test_session_id")
        assert len(session['history']) == 1
        assert session['history'][0]['request'] == "request"
        assert session['history'][0]['response'] == "response"

    def test_history_limit(self, session_manager):
        """Тест ограничения истории"""
        session_manager.create_session("test_session_id")

        # Добавляем 15 записей
        for i in range(15):
            session_manager.add_to_history("test_session_id", f"req_{i}", f"resp_{i}")

        session = session_manager.get_session("test_session_id")
        assert len(session['history']) == 10  # Только последние 10


class TestYandexHandler:
    """Тесты для YandexHandler"""

    @pytest.fixture
    def yandex_handler(self):
        """Обработчик для тестов"""
        return YandexHandler(session_timeout=300, enable_logging=False)

    def test_init(self, yandex_handler):
        """Тест инициализации"""
        assert yandex_handler.enable_logging is False
        assert yandex_handler.session_manager._timeout == 300

    def test_parse_request(self, yandex_handler):
        """Тест парсинга запроса"""
        request_data = {
            "request": {
                "original_utterance": "включи свет в гостиной",
                "command": "включи свет"
            },
            "session": {
                "session_id": "test_session",
                "message_id": 1,
                "user": {"user_id": "test_user"}
            },
            "meta": {
                "application": {"application_id": "test_app"},
                "location": {"channel": "YANDEX_STATION"}
            }
        }

        parsed = yandex_handler.parse_request(request_data)

        assert parsed['session_id'] == "test_session"
        assert parsed['message_id'] == 1
        assert parsed['command'] == "включи свет в гостиной"
        assert parsed['user_id'] == "test_user"

    def test_create_response(self, yandex_handler):
        """Тест создания ответа"""
        parsed_request = {
            'session_id': 'test_session',
            'message_id': 1,
            'command': 'включи свет',
            'user_id': 'test_user'
        }

        ai_response = AIResponse(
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
        )

        response = yandex_handler.create_response(parsed_request, ai_response)

        assert response['version'] == '1.0'
        assert response['session']['session_id'] == 'test_session'
        assert response['response']['text'] == "Включаю свет в гостиной"
        assert response['response']['end_session'] is True

    def test_create_response_with_confirmation(self, yandex_handler):
        """Тест создания ответа с подтверждением"""
        parsed_request = {
            'session_id': 'test_session',
            'message_id': 1,
            'command': 'выключи всё',
            'user_id': 'test_user'
        }

        ai_response = AIResponse(
            response="Вы действительно хотите выключить все устройства?",
            actions=[],
            confidence=0.9,
            needs_confirmation=True
        )

        response = yandex_handler.create_response(parsed_request, ai_response)

        assert response['response']['end_session'] is False
        assert 'buttons' in response['response']
        assert len(response['response']['buttons']) == 2

    def test_prepare_tts(self, yandex_handler):
        """Тест подготовки TTS"""
        text = "Включаю свет *в гостиной*"
        actions = [DeviceAction(entity_id="light.living_room", action="turn_on", data={})]

        tts = yandex_handler._prepare_tts(text, actions)

        assert "*" not in tts
        assert "<break time='500ms'/>" in tts

    def test_handle_confirmation_yes(self, yandex_handler):
        """Тест обработки подтверждения (да)"""
        parsed_request = {
            'session_id': 'test_session',
            'message_id': 1,
            'command': 'да подтверждаю',
            'user_id': 'test_user'
        }

        session_data = {
            'pending_actions': [
                DeviceAction(entity_id="light.living_room", action="turn_on", data={})
            ]
        }

        response = yandex_handler.handle_confirmation(parsed_request, session_data)

        assert response['response']['text'] == 'Выполняю действия...'
        assert 'actions' in response['response']

    def test_handle_confirmation_no(self, yandex_handler):
        """Тест обработки подтверждения (нет)"""
        parsed_request = {
            'session_id': 'test_session',
            'message_id': 1,
            'command': 'нет отмена',
            'user_id': 'test_user'
        }

        session_data = {
            'pending_actions': [
                DeviceAction(entity_id="light.living_room", action="turn_on", data={})
            ]
        }

        response = yandex_handler.handle_confirmation(parsed_request, session_data)

        assert response['response']['text'] == 'Действие отменено'
        assert 'pending_actions' not in session_data

    def test_create_error_response(self, yandex_handler):
        """Тест создания ответа с ошибкой"""
        parsed_request = {
            'session_id': 'test_session',
            'message_id': 1,
            'command': 'тест',
            'user_id': 'test_user'
        }

        response = yandex_handler.create_error_response(
            parsed_request,
            "произошла ошибка"
        )

        assert 'ошибка' in response['response']['text'].lower()
        assert response['response']['end_session'] is True

    def test_create_welcome_response(self, yandex_handler):
        """Тест создания приветственного ответа"""
        parsed_request = {
            'session_id': 'test_session',
            'message_id': 0,
            'command': 'привет',
            'user_id': 'test_user'
        }

        response = yandex_handler.create_welcome_response(parsed_request)

        assert 'здравствуйте' in response['response']['text'].lower()
        assert response['response']['end_session'] is False

    def test_get_session_history(self, yandex_handler):
        """Тест получения истории сессии"""
        session_id = "test_session"
        yandex_handler.session_manager.create_session(session_id)
        yandex_handler.session_manager.add_to_history(session_id, "req", "resp")

        history = yandex_handler.get_session_history(session_id)

        assert len(history) == 1

    def test_get_session_history_empty(self, yandex_handler):
        """Тест получения истории несуществующей сессии"""
        history = yandex_handler.get_session_history("nonexistent")

        assert history == []

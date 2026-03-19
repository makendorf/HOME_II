"""
Обработчик запросов от Яндекс Станции

Модуль для приёма и обработки webhook запросов от Яндекс Диалогов.
Формирует ответы в формате Яндекс Smart Home API.
"""
import logging
from typing import Optional, Dict, Any
from datetime import datetime
import uuid

from models import AIResponse, DeviceAction

logger = logging.getLogger(__name__)


class SessionManager:
    """Менеджер сессий для хранения контекста диалога"""

    def __init__(self, timeout: int = 300):
        """
        Инициализация менеджера сессий
        
        Args:
            timeout: Таймаут сессии в секундах
        """
        self._sessions: Dict[str, dict] = {}
        self._timeout = timeout

    def get_session(self, session_id: str) -> Optional[dict]:
        """Получение сессии по ID"""
        session = self._sessions.get(session_id)
        if session:
            # Проверяем таймаут
            last_activity = session.get('last_activity', 0)
            if (datetime.now().timestamp() - last_activity) > self._timeout:
                del self._sessions[session_id]
                return None
        return session

    def create_session(self, session_id: str) -> dict:
        """Создание новой сессии"""
        session = {
            'id': session_id,
            'created_at': datetime.now().timestamp(),
            'last_activity': datetime.now().timestamp(),
            'context': {},
            'history': []
        }
        self._sessions[session_id] = session
        return session

    def update_session(self, session_id: str, data: dict) -> None:
        """Обновление сессии"""
        session = self._sessions.get(session_id)
        if session:
            session['last_activity'] = datetime.now().timestamp()
            session.update(data)

    def add_to_history(self, session_id: str, request: str, response: str) -> None:
        """Добавление записи в историю диалога"""
        session = self._sessions.get(session_id)
        if session:
            if 'history' not in session:
                session['history'] = []
            session['history'].append({
                'request': request,
                'response': response,
                'timestamp': datetime.now().isoformat()
            })
            # Ограничиваем историю последними 10 сообщениями
            session['history'] = session['history'][-10:]


class YandexHandler:
    """
    Обработчик запросов от Яндекс Станции
    
    Обрабатывает webhook запросы и формирует ответы в формате
    Яндекс Диалогов / Smart Home API.
    """

    def __init__(self, session_timeout: int = 300, enable_logging: bool = True):
        """
        Инициализация обработчика
        
        Args:
            session_timeout: Таймаут сессии в секундах
            enable_logging: Включить логирование
        """
        self.session_manager = SessionManager(timeout=session_timeout)
        self.enable_logging = enable_logging
        
        logger.info(f"YandexHandler инициализирован (timeout: {session_timeout}s)")

    def parse_request(self, request_data: dict) -> dict:
        """
        Парсинг входящего запроса от Яндекс
        
        Args:
            request_data: Данные запроса
            
        Returns:
            dict: Распарсенные данные запроса
        """
        request = request_data.get('request', {})
        session = request_data.get('session', {})
        meta = request_data.get('meta', {})
        
        parsed = {
            'session_id': session.get('session_id', str(uuid.uuid4())),
            'message_id': session.get('message_id', 0),
            'command': request.get('original_utterance', ''),
            'command_type': request.get('command', ''),
            'payload': request.get('payload', {}),
            'user_id': session.get('user', {}).get('user_id', 'unknown'),
            'application': meta.get('application', {}).get('application_id', 'unknown'),
            'channel': meta.get('location', {}).get('channel', 'unknown'),
        }
        
        if self.enable_logging:
            logger.info(f"Запрос от пользователя {parsed['user_id']}: {parsed['command']}")
        
        return parsed

    def create_response(self, parsed_request: dict, ai_response: AIResponse,
                        session_data: Optional[dict] = None) -> dict:
        """
        Создание ответа для Яндекс Станции
        
        Args:
            parsed_request: Распарсенный запрос
            ai_response: Ответ от ИИ
            session_data: Данные сессии
            
        Returns:
            dict: Ответ в формате Яндекс Диалогов
        """
        session_id = parsed_request['session_id']
        
        # Формируем текстовый ответ
        text = ai_response.response
        
        # Если требуется подтверждение, добавляем уточнение
        if ai_response.needs_confirmation:
            text += " Подтвердите действие."
        
        # Создаем базовый ответ
        response = {
            'version': '1.0',
            'session': {
                'session_id': session_id,
                'message_id': parsed_request.get('message_id', 0) + 1,
                'user': {'user_id': parsed_request.get('user_id', 'unknown')}
            },
            'response': {
                'text': text,
                'tts': self._prepare_tts(text, ai_response.actions),
                'end_session': False
            }
        }
        
        # Если есть действия и не требуется подтверждение, завершаем сессию
        if ai_response.actions and not ai_response.needs_confirmation:
            response['response']['end_session'] = True
        
        # Добавляем кнопки для подтверждения если нужно
        if ai_response.needs_confirmation:
            response['response']['buttons'] = [
                {'title': 'Да, подтверждаю', 'hide': False},
                {'title': 'Нет, отмена', 'hide': False}
            ]
        
        return response

    def _prepare_tts(self, text: str, actions: list[DeviceAction]) -> str:
        """
        Подготовка текста для TTS (Text-to-Speech)
        
        Args:
            text: Исходный текст
            actions: Список действий
            
        Returns:
            str: Текст для TTS с SSML разметкой
        """
        # Базовая очистка для TTS
        tts_text = text
        
        # Удаляем специальные символы
        tts_text = tts_text.replace('*', '')
        tts_text = tts_text.replace('_', '')
        
        # Добавляем паузы если есть действия
        if actions:
            tts_text += " <break time='500ms'/>"
        
        return tts_text

    def handle_confirmation(self, parsed_request: dict, session_data: dict) -> dict:
        """
        Обработка подтверждения действия
        
        Args:
            parsed_request: Распарсенный запрос
            session_data: Данные сессии
            
        Returns:
            dict: Ответ для Яндекс
        """
        command = parsed_request['command'].lower()
        
        if command in ['да', 'да подтверждаю', 'подтверждаю', 'ок', 'хорошо']:
            # Пользователь подтвердил действие
            pending_actions = session_data.get('pending_actions', [])
            
            if pending_actions:
                return {
                    'version': '1.0',
                    'session': {
                        'session_id': parsed_request['session_id'],
                        'message_id': parsed_request.get('message_id', 0) + 1,
                    },
                    'response': {
                        'text': 'Выполняю действия...',
                        'end_session': True,
                        'actions': pending_actions  # Специальное поле для передачи действий
                    }
                }
            else:
                return self._create_simple_response(
                    parsed_request,
                    'Нет ожидающих действий для подтверждения'
                )
        
        elif command in ['нет', 'нет отмена', 'отмена', 'не надо']:
            # Пользователь отменил действие
            session_data.pop('pending_actions', None)
            return self._create_simple_response(
                parsed_request,
                'Действие отменено'
            )
        
        else:
            return self._create_simple_response(
                parsed_request,
                'Пожалуйста, подтвердите или отмените действие'
            )

    def _create_simple_response(self, parsed_request: dict, text: str,
                                end_session: bool = True) -> dict:
        """Создание простого текстового ответа"""
        return {
            'version': '1.0',
            'session': {
                'session_id': parsed_request['session_id'],
                'message_id': parsed_request.get('message_id', 0) + 1,
                'user': {'user_id': parsed_request.get('user_id', 'unknown')}
            },
            'response': {
                'text': text,
                'end_session': end_session
            }
        }

    def create_error_response(self, parsed_request: dict, 
                              error_message: str = 'Произошла ошибка') -> dict:
        """
        Создание ответа с ошибкой
        
        Args:
            parsed_request: Распарсенный запрос
            error_message: Текст ошибки
            
        Returns:
            dict: Ответ с ошибкой
        """
        logger.error(f"Ошибка при обработке запроса: {error_message}")
        
        return {
            'version': '1.0',
            'session': {
                'session_id': parsed_request['session_id'],
                'message_id': parsed_request.get('message_id', 0) + 1,
                'user': {'user_id': parsed_request.get('user_id', 'unknown')}
            },
            'response': {
                'text': f'Извините, {error_message}. Попробуйте ещё раз.',
                'end_session': True
            }
        }

    def create_welcome_response(self, parsed_request: dict) -> dict:
        """Создание приветственного ответа"""
        return self._create_simple_response(
            parsed_request,
            'Здравствуйте! Я ваш умный домашний ассистент. Чем могу помочь?',
            end_session=False
        )

    def extract_action_from_request(self, parsed_request: dict) -> Optional[DeviceAction]:
        """
        Извлечение действия из запроса (для простых команд)
        
        Args:
            parsed_request: Распарсенный запрос
            
        Returns:
            DeviceAction или None
        """
        command = parsed_request['command'].lower()
        payload = parsed_request.get('payload', {})
        
        # Пример обработки простых команд
        if 'включи' in command and 'свет' in command:
            return DeviceAction(
                entity_id='light.main',
                action='turn_on',
                data={}
            )
        
        return None

    def get_session_history(self, session_id: str) -> list[dict]:
        """Получение истории сессии"""
        session = self.session_manager.get_session(session_id)
        if session:
            return session.get('history', [])
        return []

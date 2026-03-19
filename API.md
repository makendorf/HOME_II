# API Документация

## Base URL

```
http://localhost:8000
```

## Аутентификация

В текущей версии API не требует аутентификации для локального использования. Для продакшена рекомендуется добавить API keys.

---

## Health Endpoints

### GET /api/health

Проверка состояния сервиса.

**Ответ:**
```json
{
  "status": "healthy",
  "llm_available": true,
  "ha_connected": true,
  "devices_cached": 15
}
```

**Статусы:**
- `healthy` - все сервисы доступны
- `degraded` - один или более сервисов недоступны

---

### GET /api/ready

Проверка готовности сервиса к обработке запросов.

**Ответ:**
```json
{
  "ready": true
}
```

---

## Home Assistant Endpoints

### POST /api/ha/data

Получение данных от Home Assistant. Используется HA для отправки состояний устройств.

**Тело запроса:**
```json
{
  "devices": [
    {
      "entity_id": "light.living_room",
      "state": "on",
      "attributes": {
        "friendly_name": "Свет в гостиной",
        "brightness": 200
      },
      "last_changed": "2024-01-01T12:00:00Z",
      "last_updated": "2024-01-01T12:00:00Z"
    }
  ],
  "timestamp": "2024-01-01T12:00:00Z"
}
```

**Ответ:**
```json
{
  "success": true,
  "message": "Получено 15 устройств",
  "data": {
    "timestamp": "2024-01-01T12:00:00Z"
  }
}
```

---

### GET /api/ha/devices

Получение списка устройств из кэша.

**Параметры:**
- `refresh` (bool) - принудительно обновить кэш из HA

**Ответ:**
```json
{
  "success": true,
  "message": "Найдено 15 устройств",
  "data": {
    "count": 15
  },
  "devices": [
    {
      "entity_id": "light.living_room",
      "state": "on",
      "attributes": {
        "friendly_name": "Свет в гостиной",
        "unit_of_measurement": null,
        "device_class": null,
        "icon": null,
        "supported_features": ["brightness", "color_temp"],
        "extra": {}
      },
      "last_changed": "2024-01-01T12:00:00Z",
      "last_updated": "2024-01-01T12:00:00Z",
      "context": {}
    }
  ]
}
```

---

### POST /api/ha/device/{entity_id}/action

Выполнение действия над устройством.

**Параметры пути:**
- `entity_id` - ID устройства (например, `light.living_room`)

**Тело запроса:**
```json
{
  "entity_id": "light.living_room",
  "action": "turn_on",
  "data": {
    "brightness": 200,
    "transition": 1
  }
}
```

**Ответ:**
```json
{
  "success": true,
  "message": "Действие выполнено",
  "action": {
    "entity_id": "light.living_room",
    "action": "turn_on",
    "data": {"brightness": 200}
  },
  "result": "success"
}
```

**Поддерживаемые действия:**
- `turn_on` - включить
- `turn_off` - выключить
- `toggle` - переключить
- `set_brightness` - установить яркость (0-255)
- `set_color_temp` - установить цветовую температуру
- `set_temperature` - установить температуру (10-35°C)
- `set_cover_position` - установить позицию штор (0-100)
- `open_cover` / `close_cover` - открыть/закрыть шторы
- `volume_set` - установить громкость
- `select_option` - выбрать опцию

---

## Yandex Station Endpoints

### POST /api/yandex/webhook

Webhook для Яндекс Станции. Основной endpoint для обработки голосовых команд.

**Тело запроса (от Яндекс):**
```json
{
  "meta": {
    "application": {
      "application_id": "ru.yandex.searchplugin"
    },
    "location": {
      "channel": "YANDEX_STATION"
    }
  },
  "request": {
    "command": "включи свет в гостиной",
    "original_utterance": "включи свет в гостиной",
    "payload": {}
  },
  "session": {
    "session_id": "abc123",
    "message_id": 1,
    "user": {
      "user_id": "user123"
    }
  },
  "version": "1.0"
}
```

**Ответ:**
```json
{
  "version": "1.0",
  "session": {
    "session_id": "abc123",
    "message_id": 2,
    "user": {
      "user_id": "user123"
    }
  },
  "response": {
    "text": "Включаю свет в гостиной",
    "tts": "Включаю свет в гостиной <break time='500ms'/>",
    "end_session": true,
    "buttons": [
      {"title": "Да, подтверждаю", "hide": false},
      {"title": "Нет, отмена", "hide": false}
    ]
  }
}
```

**Логика работы:**

1. **Простая команда** (например, "включи свет"):
   - ИИ анализирует команду
   - Возвращает действия с `needs_confirmation: false`
   - Действия выполняются автоматически
   - `end_session: true`

2. **Команда с подтверждением** (например, "выключи всё"):
   - ИИ возвращает `needs_confirmation: true`
   - Действия сохраняются в сессии
   - `end_session: false` (ожидание ответа)
   - При подтверждении действия выполняются

---

### GET /api/yandex/session/{session_id}/history

Получение истории сессии.

**Ответ:**
```json
{
  "success": true,
  "message": "История из 5 записей",
  "data": {
    "history": [
      {
        "request": "включи свет в гостиной",
        "response": "Включаю свет в гостиной",
        "timestamp": "2024-01-01T12:00:00Z"
      }
    ]
  }
}
```

---

## AI Assistant Endpoints

### POST /api/ai/process

Прямая обработка команды через ИИ (для тестирования).

**Параметры:**
- `command` (string) - текстовая команда
- `use_cache` (bool) - использовать кэш устройств

**Пример:**
```
POST /api/ai/process?command=включи+свет+в+гостиной&use_cache=true
```

**Ответ:**
```json
{
  "response": "Включаю свет в гостиной",
  "actions": [
    {
      "entity_id": "light.living_room",
      "action": "turn_on",
      "data": {}
    }
  ],
  "confidence": 0.95,
  "needs_confirmation": false
}
```

**Поля ответа:**
- `response` - текстовый ответ пользователю
- `actions` - список действий для выполнения
- `confidence` - уверенность ИИ (0.0-1.0)
- `needs_confirmation` - требуется ли подтверждение

---

### GET /api/ai/devices

Получение списка устройств из кэша ИИ.

**Ответ:**
```json
{
  "success": true,
  "message": "Найдено 15 устройств",
  "data": {
    "devices": [
      {
        "entity_id": "light.living_room",
        "state": "on",
        ...
      }
    ]
  }
}
```

---

### POST /api/ai/refresh

Принудительное обновление кэша устройств.

**Ответ:**
```json
{
  "success": true,
  "message": "Кэш обновлён: 15 устройств",
  "data": {
    "count": 15
  }
}
```

---

## Форматы данных

### DeviceState (Устройство)

```json
{
  "entity_id": "light.living_room",
  "state": "on",
  "attributes": {
    "friendly_name": "Свет в гостиной",
    "unit_of_measurement": null,
    "device_class": "light",
    "icon": "mdi:lightbulb",
    "supported_features": ["brightness", "color_temp"],
    "extra": {
      "brightness": 200,
      "color_temp": 4000
    }
  },
  "last_changed": "2024-01-01T12:00:00Z",
  "last_updated": "2024-01-01T12:00:00Z",
  "context": {
    "id": "context_id",
    "parent_id": null,
    "user_id": "user_id"
  }
}
```

### DeviceAction (Действие)

```json
{
  "entity_id": "light.living_room",
  "action": "turn_on",
  "data": {
    "brightness": 200,
    "transition": 1,
    "color_temp": 4000
  }
}
```

### AIResponse (Ответ ИИ)

```json
{
  "response": "Включаю свет в гостиной. Яркость установлена на 80%",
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
```

---

## Коды ошибок

### 4xx Client Errors

| Код | Описание |
|-----|----------|
| 400 | Неверный формат запроса |
| 404 | Ресурс не найден |
| 422 | Ошибка валидации данных |

### 5xx Server Errors

| Код | Описание |
|-----|----------|
| 500 | Внутренняя ошибка сервера |
| 503 | Сервис недоступен |

**Пример ответа с ошибкой:**
```json
{
  "detail": "HA недоступен: Connection timeout"
}
```

---

## Rate Limiting

В текущей версии rate limiting не реализован. Для продакшена рекомендуется добавить:
- Максимум 10 запросов в секунду от одного клиента
- Максимум 100 запросов в минуту

---

## Swagger UI

Интерактивная документация доступна по адресу:
```
http://localhost:8000/docs
```

ReDoc:
```
http://localhost:8000/redoc
```

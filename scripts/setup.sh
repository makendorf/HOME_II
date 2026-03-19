#!/bin/bash
# Скрипт установки проекта умного дома с ИИ

set -e

echo "=== Установка проекта Умный дом с ИИ ==="

# Проверка Python
if ! command -v python3 &> /dev/null; then
    echo "Ошибка: Python 3 не найден"
    exit 1
fi

PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
echo "Найден Python $PYTHON_VERSION"

# Создание виртуального окружения
echo "Создание виртуального окружения..."
python3 -m venv venv

# Активация виртуального окружения
echo "Активация виртуального окружения..."
source venv/bin/activate

# Установка зависимостей
echo "Установка зависимостей..."
pip install --upgrade pip
pip install -r requirements.txt

# Создание директорий
echo "Создание директорий..."
mkdir -p logs
mkdir -p config

# Копирование .env из примера
if [ ! -f .env ]; then
    echo "Создание .env файла из примера..."
    cp .env.example .env
    echo "ВНИМАНИЕ: Отредактируйте .env файл и укажите HA_TOKEN!"
fi

# Проверка LMStudio
echo ""
echo "=== Проверка LMStudio ==="
echo "Убедитесь, что LMStudio запущен и модель Qwen загружена"
echo "LMStudio должен быть доступен на http://localhost:1234"

# Проверка Home Assistant
echo ""
echo "=== Проверка Home Assistant ==="
echo "Убедитесь, что Home Assistant запущен и доступен"
echo "Создайте Long-Lived Access Token в профиле пользователя HA"

echo ""
echo "=== Установка завершена ==="
echo ""
echo "Для запуска выполните:"
echo "  source venv/bin/activate"
echo "  python src/main.py"
echo ""
echo "Или используйте Docker:"
echo "  docker-compose up -d"

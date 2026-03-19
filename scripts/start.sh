#!/bin/bash
# Скрипт запуска проекта умного дома с ИИ

set -e

echo "=== Запуск проекта Умный дом с ИИ ==="

# Проверка виртуального окружения
if [ ! -d "venv" ]; then
    echo "Виртуальное окружение не найдено. Запустите scripts/setup.sh"
    exit 1
fi

# Активация виртуального окружения
source venv/bin/activate

# Проверка .env
if [ ! -f ".env" ]; then
    echo ".env файл не найден. Скопируйте .env.example в .env"
    exit 1
fi

# Запуск приложения
echo "Запуск FastAPI приложения..."
python src/main.py

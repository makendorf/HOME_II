@echo off
REM Скрипт установки проекта умного дома с ИИ (Windows)

echo === Установка проекта Умный дом с ИИ ===

REM Проверка Python
python --version >nul 2>&1
if errorlevel 1 (
    echo Ошибка: Python не найден
    exit /b 1
)

echo Найден Python

REM Создание виртуального окружения
echo Создание виртуального окружения...
python -m venv venv

REM Активация виртуального окружения
echo Активация виртуального окружения...
call venv\Scripts\activate.bat

REM Установка зависимостей
echo Установка зависимостей...
python -m pip install --upgrade pip
pip install -r requirements.txt

REM Создание директорий
echo Создание директорий...
if not exist logs mkdir logs
if not exist config mkdir config

REM Копирование .env из примера
if not exist .env (
    echo Создание .env файла из примера...
    copy .env.example .env
    echo ВНИМАНИЕ: Отредактируйте .env файл и укажите HA_TOKEN!
)

echo.
echo === Установка завершена ===
echo.
echo Для запуска выполните:
echo   call venv\Scripts\activate
echo   python src\main.py
echo.
echo Или используйте Docker:
echo   docker-compose up -d

pause

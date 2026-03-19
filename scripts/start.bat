@echo off
REM Скрипт запуска проекта умного дома с ИИ (Windows)

echo === Запуск проекта Умный дом с ИИ ===

REM Проверка виртуального окружения
if not exist venv (
    echo Виртуальное окружение не найдено. Запустите scripts\setup.bat
    exit /b 1
)

REM Активация виртуального окружения
call venv\Scripts\activate.bat

REM Проверка .env
if not exist .env (
    echo .env файл не найден. Скопируйте .env.example в .env
    exit /b 1
)

REM Запуск приложения
echo Запуск FastAPI приложения...
python src\main.py

pause

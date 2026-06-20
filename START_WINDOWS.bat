@echo off
title MAZE Launcher
cd /d "%~dp0"
echo ==========================================
echo        MAZE - первый запуск
 echo ==========================================
echo.
where python >nul 2>nul
if errorlevel 1 (
  echo Python не найден.
  echo Установи Python с https://www.python.org/downloads/
  echo В установщике обязательно включи Add Python to PATH.
  pause
  exit /b
)
if not exist venv (
  echo Создаю виртуальное окружение...
  python -m venv venv
)
echo Включаю окружение...
call venv\Scripts\activate.bat
echo Устанавливаю нужные библиотеки...
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Запускаю MAZE...
echo Когда появится строка Uvicorn running, открой браузер:
echo http://127.0.0.1:8000
echo.
start http://127.0.0.1:8000
uvicorn main:app --reload
pause

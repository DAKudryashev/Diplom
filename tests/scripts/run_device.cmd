@echo off
REM Сервер и UI должны быть уже запущены на хосте:
REM   uvicorn app.main:app --host 0.0.0.0 --port 8000
REM   cd frontend && npm run dev

REM Поднимаемся в tests\ — там и scripts\, и docker-compose.yml
cd /d "%~dp0.."

python scripts\prepare_demo.py
if errorlevel 1 exit /b 1

docker compose up --build device
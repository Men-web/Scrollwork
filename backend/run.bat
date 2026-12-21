@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=C://Users//ABC18//AppData//Local//Programs//Python//Python312//python.exe"
if not exist "%PY%" (
  echo [ERROR] Python not found: %PY%
  pause
  exit /b 1
)
echo Starting voice-assistant backend  http://127.0.0.1:8000  (docs: /docs)
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause

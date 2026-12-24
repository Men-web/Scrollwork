@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ".\backup_pull.ps1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File ".\backup_pull.ps1" %*
) else (
  set "PY=C:\Users\ABC18\AppData\Local\Programs\Python\Python312\python.exe"
  if not exist "%PY%" set "PY=python"
  "%PY%" backup_pull.py %*
)
echo.
pause

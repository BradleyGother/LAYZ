@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo LAZY is not installed yet. Run install_windows.bat first.
    pause
    exit /b 1
)

where ollama >nul 2>nul
if errorlevel 1 (
    echo Warning: Ollama was not found in PATH.
    echo Install/start Ollama and ensure your configured model is available.
    echo.
)

call ".venv\Scripts\activate.bat"
echo Starting LAZY 5.2 at http://127.0.0.1:8765
echo Keep this window open while using LAZY.
python -m uvicorn app:app --host 127.0.0.1 --port 8765
pause

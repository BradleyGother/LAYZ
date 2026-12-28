@echo off
setlocal
cd /d "%~dp0"
echo ========================================
echo       LAZY DESKTOP ASSISTANT 5.4
echo ========================================
where py >nul 2>nul
if errorlevel 1 (
 echo Python was not found. Install Python 3.10+ from https://www.python.org/downloads/
 pause
 exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
 py -3 -m venv .venv
 if errorlevel 1 goto failed
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -r requirements.txt
if errorlevel 1 goto failed
if not exist ".env" copy ".env.example" ".env" >nul
python download_voice_model.py
if errorlevel 1 goto failed
echo.
echo Installation complete. Ensure Ollama is running with both configured models.
echo Run run_windows.bat to start LAZY.
pause
exit /b 0
:failed
echo Installation failed. Review the error above.
pause
exit /b 1

@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul || (echo Python 3.10+ is required. & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
if errorlevel 1 goto failed
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -r requirements.txt
if errorlevel 1 goto failed
python download_voice_model.py
if errorlevel 1 goto failed
echo LAZY 6.0 development dependencies and offline voice model installed.
echo Ensure Ollama is running with qwen2.5vl:3b before starting.
pause
exit /b 0
:failed
echo Installation failed. Review the error above.
pause
exit /b 1

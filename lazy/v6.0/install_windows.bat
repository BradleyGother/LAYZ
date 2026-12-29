@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul || (echo Python 3.12 64-bit is required. & pause & exit /b 1)
py -3.12 --version >nul 2>nul || (echo Python 3.12 is required for the local Hush model. & pause & exit /b 1)
py -3.12 -c "import struct,sys; sys.exit(0 if struct.calcsize('P') == 8 else 1)" >nul 2>nul
if errorlevel 1 (echo 64-bit Python 3.12 is required. & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 goto failed
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -r requirements.txt
if errorlevel 1 goto failed
python download_voice_model.py
if errorlevel 1 goto failed
echo LAZY 6.0.16 dependencies and local offline voice models installed.
echo Hush and AEC processing run locally. No microphone recordings are saved.
echo Ensure Ollama is running with qwen2.5vl:3b before starting.
pause
exit /b 0
:failed
echo Installation failed. Review the error above.
pause
exit /b 1

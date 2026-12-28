@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo           LAZY 5.2 INSTALLER
echo ========================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo Python launcher was not found.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/
    echo Make sure Python is added to PATH, then run this installer again.
    pause
    exit /b 1
)

py -3.10 --version >nul 2>nul
if errorlevel 1 (
    py -3 --version
    if errorlevel 1 (
        echo Python 3 was not found.
        pause
        exit /b 1
    )
)

if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
    if errorlevel 1 (
        echo Could not create the virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -r requirements.txt
if errorlevel 1 goto failed

if not exist ".env" copy ".env.example" ".env" >nul

echo.
echo Installation complete.
echo Ensure Ollama is installed, then run run_windows.bat.
pause
exit /b 0

:failed
echo.
echo Installation failed. Check the error above and try again.
pause
exit /b 1

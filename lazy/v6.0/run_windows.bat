@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Run install_windows.bat first. & exit /b 1)
call ".venv\Scripts\activate.bat"
echo Starting LAZY 6.0 at http://127.0.0.1:8766
python run_lazy.py
exit /b %errorlevel%

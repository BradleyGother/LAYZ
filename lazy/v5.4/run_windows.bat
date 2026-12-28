@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run install_windows.bat first.
 exit /b 1
)
call ".venv\Scripts\activate.bat"
echo Starting LAZY Desktop Assistant at http://127.0.0.1:8765
echo Close the LAZY browser tab or use the Close LAZY button to stop the service.
python run_lazy.py
exit /b %errorlevel%

@echo off
setlocal
cd /d "%~dp0"
echo LAZY local performance benchmark
echo ================================
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python launcher "py" was not found.
  echo Install Python 3.10 or newer, or run benchmark.py with your Python executable.
  pause
  exit /b 1
)
py -3 benchmark.py
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" (
  echo Benchmark did not complete successfully. Read the message above.
) else (
  echo Benchmark completed. Your JSON report is in compatibility\benchmark-results.
)
pause
exit /b %RESULT%

@echo off
setlocal
cd /d "%~dp0"
echo LAZY isolated per-GPU benchmark
echo ===============================
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python launcher "py" was not found.
  echo This tool uses only the Python standard library.
  pause
  exit /b 1
)
echo This test starts temporary isolated Ollama servers on unused local ports.
echo It does not stop or reconfigure your normal Ollama server.
echo Make sure qwen2.5:3b and qwen2.5vl:3b are already installed.
echo If you just ran the original benchmark, wait for its models to unload first.
echo.
py -3 gpu_benchmark.py
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" (
  echo GPU benchmark could not complete all device tests.
  echo Check benchmark-results for the JSON diagnostic report and Ollama logs.
) else (
  echo GPU benchmark completed. Reports are in compatibility\benchmark-results.
)
pause
exit /b %RESULT%

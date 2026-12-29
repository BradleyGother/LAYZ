@echo off
setlocal
cd /d "%~dp0\..\.."
echo LAZY local performance benchmark
echo.
echo Make sure LAZY is running at http://127.0.0.1:8766 and Ollama is running.
echo This test does not launch apps or type into your desktop.
echo.
py -3 benchmark-results\tools\run_lazy_benchmark.py
if errorlevel 1 (
  echo.
  echo Benchmark did not complete. Review the error above.
)
echo.
pause

@echo off
setlocal
cd /d "%~dp0"
echo LAZY isolated GPU benchmark
echo ===========================
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python launcher "py" was not found.
  echo This tool uses only the Python standard library.
  pause
  exit /b 1
)
echo Choose which graphics adapter to test independently:
echo.
echo   1. AMD Radeon RX 9060 XT (ROCm and Vulkan)
echo   2. Intel UHD Graphics 730 (Vulkan)
echo   3. Both adapters, one isolated backend test at a time
echo.
choice /c 123 /n /m "Select 1, 2 or 3: "
if errorlevel 3 set "GPU=all"
if errorlevel 2 if not defined GPU set "GPU=intel"
if errorlevel 1 if not defined GPU set "GPU=amd"
echo.
echo Selected test: %GPU%
echo Temporary Ollama servers will use separate localhost ports.
echo The normal Ollama server will not be stopped or reconfigured.
echo Existing models are reused; no models or packages are downloaded.
echo.
py -3 gpu_benchmark.py --gpu %GPU%
set "RESULT=%ERRORLEVEL%"
echo.
if errorlevel 1 (
  echo GPU benchmark could not start the requested tests.
  echo Check benchmark-results for the diagnostic report.
) else (
  echo GPU test run finished. Check benchmark-results for each PASS, INCONCLUSIVE or FAIL result.
)
pause
exit /b %RESULT%

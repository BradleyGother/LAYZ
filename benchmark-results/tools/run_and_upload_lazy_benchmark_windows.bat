@echo off
setlocal
cd /d "%~dp0\..\.."
echo LAZY benchmark - run and upload
echo.
echo This will run a fresh local benchmark, then offer to submit the result to GitHub.
echo GitHub CLI must be installed and signed in first: gh auth login
echo.
py -3 benchmark-results\tools\run_lazy_benchmark.py
if errorlevel 1 (
  echo.
  echo Benchmark failed. No upload was attempted.
  pause
  exit /b 1
)
echo.
py -3 benchmark-results\tools\upload_latest_benchmark.py
if errorlevel 1 (
  echo.
  echo Upload did not complete. The local benchmark JSON is still available.
)
echo.
pause

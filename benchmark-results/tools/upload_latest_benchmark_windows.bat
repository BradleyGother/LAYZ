@echo off
setlocal
cd /d "%~dp0\..\.."
echo LAZY benchmark automatic uploader
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher was not found. Install Python 3.12 or repair the Python launcher.
  pause
  exit /b 1
)
where gh >nul 2>nul
if errorlevel 1 (
  echo GitHub CLI was not found.
  echo Install GitHub CLI from https://cli.github.com/ and sign in once with: gh auth login
  pause
  exit /b 1
)
py -3 benchmark-results\tools\upload_latest_benchmark.py
if errorlevel 1 (
  echo.
  echo Upload was not completed. Your local result has not been deleted.
)
echo.
pause

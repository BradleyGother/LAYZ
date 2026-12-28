@echo off
setlocal
cd /d "%~dp0"

if not exist "app.py" (
  echo ERROR: app.py was not found. Put this file inside your LAZY 5.4 folder.
  pause
  exit /b 1
)
if not exist "run_windows.bat" (
  echo ERROR: run_windows.bat was not found. This does not look like the LAZY 5.4 folder.
  pause
  exit /b 1
)

echo.
echo LAZY 5.4 - enabling in-app updates
echo This replaces only app.py and adds update_manager.py.
echo Your .env, .venv and models folder will not be changed.
echo.
pause

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $base=(Get-Location).Path; $backup=Join-Path $base '.lazy_update\bootstrap_backup'; New-Item -ItemType Directory -Force -Path $backup | Out-Null; Copy-Item (Join-Path $base 'app.py') (Join-Path $backup 'app.py') -Force; if (Test-Path (Join-Path $base 'update_manager.py')) { Copy-Item (Join-Path $base 'update_manager.py') (Join-Path $backup 'update_manager.py') -Force }; $tmp=Join-Path $env:TEMP ('lazy-bootstrap-'+[guid]::NewGuid().ToString()); New-Item -ItemType Directory -Path $tmp | Out-Null; try { Invoke-WebRequest 'https://raw.githubusercontent.com/BradleyGother/LAYZ/main/lazy/v5.4/app.py' -OutFile (Join-Path $tmp 'app.py'); Invoke-WebRequest 'https://raw.githubusercontent.com/BradleyGother/LAYZ/main/lazy/v5.4/update_manager.py' -OutFile (Join-Path $tmp 'update_manager.py'); Move-Item (Join-Path $tmp 'app.py') (Join-Path $base 'app.py') -Force; Move-Item (Join-Path $tmp 'update_manager.py') (Join-Path $base 'update_manager.py') -Force; Write-Host 'Update support installed successfully.' -ForegroundColor Green } catch { Copy-Item (Join-Path $backup 'app.py') (Join-Path $base 'app.py') -Force; if (Test-Path (Join-Path $backup 'update_manager.py')) { Copy-Item (Join-Path $backup 'update_manager.py') (Join-Path $base 'update_manager.py') -Force } elseif (Test-Path (Join-Path $base 'update_manager.py')) { Remove-Item (Join-Path $base 'update_manager.py') -Force }; throw } finally { if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force } }"
if errorlevel 1 (
  echo.
  echo Setup failed. Your original app.py was restored where possible.
  pause
  exit /b 1
)

echo.
echo Update support is ready.
echo Double-click run_windows.bat to start LAZY again.
pause

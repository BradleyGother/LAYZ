@echo off
setlocal
cd /d "%~dp0"

echo.
echo LAZY 6.0 - Application updater
echo --------------------------------
echo This downloads the latest LAZY 6.0 development application files.
echo Your .venv, downloaded models, .env settings and log files are preserved.
echo.

where powershell.exe >nul 2>nul
if errorlevel 1 (
  echo ERROR: Windows PowerShell was not found.
  pause
  exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; $repo = 'BradleyGother/LAYZ'; $branch = 'development/lazy-6.0-autonomous-assistant'; $url = 'https://github.com/' + $repo + '/archive/refs/heads/' + $branch + '.zip'; $work = Join-Path $env:TEMP ('lazy6-update-' + [guid]::NewGuid().ToString('N')); $zip = Join-Path $work 'source.zip'; $extract = Join-Path $work 'source'; try { New-Item -ItemType Directory -Path $extract -Force | Out-Null; Write-Host 'Downloading latest LAZY 6.0 files...'; Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing; Expand-Archive -LiteralPath $zip -DestinationPath $extract -Force; $root = Get-ChildItem -LiteralPath $extract -Directory | Where-Object { $_.Name -like 'LAYZ-*' } | Select-Object -First 1; if (-not $root) { throw 'The downloaded repository archive has an unexpected structure.' }; $source = Join-Path $root.FullName 'lazy\v6.0'; if (-not (Test-Path (Join-Path $source 'app.py')) -or -not (Test-Path (Join-Path $source 'run_windows.bat'))) { throw 'The downloaded archive does not contain a valid LAZY 6.0 application folder.' }; Write-Host 'Updating application files while preserving local environment and data...'; & robocopy.exe $source (Get-Location).Path /E /R:2 /W:2 /XD '.venv' 'models' '__pycache__' /XF '.env' '*.log'; $code = $LASTEXITCODE; if ($code -ge 8) { throw ('Robocopy failed with exit code ' + $code) }; Write-Host 'LAZY 6.0 application files updated successfully.'; Write-Host 'Your Python packages and AI models were not changed.'; Write-Host 'If a future release changes requirements.txt, follow its compatibility notes before reinstalling dependencies.' } catch { Write-Error $_; exit 1 } finally { if (Test-Path $work) { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue } }"
if errorlevel 1 (
  echo.
  echo Update failed. Your existing installation has not been intentionally removed.
  pause
  exit /b 1
)

echo.
echo Update complete. You can now run run_windows.bat.
pause
exit /b 0

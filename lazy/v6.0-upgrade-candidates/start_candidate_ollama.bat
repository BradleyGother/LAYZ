@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_candidate_ollama.ps1"
if errorlevel 1 (
  echo Candidate Ollama setup failed. The installed Ollama was not changed.
  pause
  exit /b 1
)
pause

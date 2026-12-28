@echo off
setlocal
cd /d "%~dp0"
set "REPORTS=benchmark-results"
set "SCRIPT=benchmark_upgrade.py"

where python >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python was not found on PATH.
  exit /b 1
)
if not exist "%SCRIPT%" (
  echo ERROR: %SCRIPT% is missing.
  exit /b 1
)

echo Checking the existing Ollama server on port 11434...
powershell -NoProfile -Command "try {$v=Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 3; Write-Host ('Baseline Ollama '+$v.version)} catch {exit 1}"
if errorlevel 1 (
  echo ERROR: Start the normal Ollama server before running comparisons.
  exit /b 1
)
echo Checking isolated candidate Ollama on port 11435...
powershell -NoProfile -Command "try {$v=Invoke-RestMethod 'http://127.0.0.1:11435/api/version' -TimeoutSec 3; if($v.version -ne '0.40.26'){throw 'Wrong candidate version'}; Write-Host ('Candidate Ollama '+$v.version)} catch {exit 1}"
if errorlevel 1 (
  echo ERROR: Start start_candidate_ollama.bat first.
  exit /b 1
)

echo.
echo [1/3] Existing Ollama + existing Qwen 2.5 models
set "LAZY_OLLAMA_API=http://127.0.0.1:11434"
python "%SCRIPT%" --text-model qwen2.5:3b --vision-model qwen2.5vl:3b --runs 3 --output-dir "%REPORTS%\baseline-installed"
if errorlevel 1 goto failed

echo.
echo [2/3] Candidate Ollama + same Qwen 2.5 models
set "LAZY_OLLAMA_API=http://127.0.0.1:11435"
python "%SCRIPT%" --text-model qwen2.5:3b --vision-model qwen2.5vl:3b --runs 3 --output-dir "%REPORTS%\candidate-ollama-baseline-models"
if errorlevel 1 goto failed

echo.
echo [3/3] Candidate Ollama + Qwen 3.5 4B text and vision
python "%SCRIPT%" --text-model qwen3.5:4b --vision-model qwen3.5:4b --runs 3 --output-dir "%REPORTS%\candidate-qwen3.5-4b"
if errorlevel 1 goto failed

echo.
echo PASS: All three benchmark suites completed.
echo Reports are saved under %REPORTS%.
echo Check the captured /api/ps data and GPU diagnostic logs before interpreting acceleration results.
exit /b 0

:failed
echo.
echo ERROR: A benchmark suite failed. Earlier JSON reports have been retained.
exit /b 1

@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f=Join-Path '%~dp0' '.upgrade-test\ollama.pid'; if(!(Test-Path $f)){Write-Host 'No candidate Ollama PID file found.'; exit 0}; $id=[int](Get-Content $f); $p=Get-Process -Id $id -ErrorAction SilentlyContinue; if($p){$w=Get-CimInstance Win32_Process -Filter ('ProcessId='+$id); if($w -and $w.ExecutablePath -like '*ollama-0.40.26*ollama.exe'){Stop-Process -Id $id -Force; Write-Host 'Stopped isolated Ollama candidate.'}else{Write-Host 'PID no longer matches the candidate executable; not stopping it.'}}; Remove-Item $f -Force"
pause

@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo LAZY benchmark package updater
echo ===============================
echo.
echo This will update only the benchmark scripts, launchers and instructions.
echo It will not update Python, Ollama, models, graphics drivers or LAZY itself.
echo.
echo Please close any running benchmark before continuing.
echo.

where powershell.exe >nul 2>nul
if errorlevel 1 (
  echo ERROR: Windows PowerShell was not found.
  pause
  exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $owner='BradleyGother'; $repo='LAYZ'; $branch='testing/5.5-compatibility-python314-ollama-qwen-vosk'; $api='https://api.github.com/repos/'+$owner+'/'+$repo; $headers=@{'User-Agent'='LAZY-Benchmark-Updater';'Accept'='application/vnd.github+json'}; $branches=Invoke-RestMethod -Uri ($api+'/branches?per_page=100') -Headers $headers; $b=$branches | Where-Object { $_.name -eq $branch } | Select-Object -First 1; if(-not $b){throw 'Approved testing branch not found.'}; $commit=[string]$b.commit.sha; $treeSha=[string]$b.commit.commit.tree.sha; $tree=Invoke-RestMethod -Uri ($api+'/git/trees/'+$treeSha+'?recursive=1') -Headers $headers; if($tree.truncated){throw 'GitHub tree was truncated.'}; $entry=$tree.tree | Where-Object { $_.path -eq 'compatibility/update_benchmark_package.ps1' -and $_.type -eq 'blob' } | Select-Object -First 1; if(-not $entry){throw 'Updater script is missing from approved branch.'}; $url='https://raw.githubusercontent.com/'+$owner+'/'+$repo+'/'+$commit+'/compatibility/update_benchmark_package.ps1'; $tmp=$env:TEMP+'\LAZY_Benchmark_Updater_'+[guid]::NewGuid().ToString('N')+'.ps1'; Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing; $bytes=[IO.File]::ReadAllBytes($tmp); $header=[Text.Encoding]::ASCII.GetBytes('blob '+$bytes.Length+[char]0); $all=New-Object byte[] ($header.Length+$bytes.Length); [Array]::Copy($header,0,$all,0,$header.Length); [Array]::Copy($bytes,0,$all,$header.Length,$bytes.Length); $sha=[Security.Cryptography.SHA1]::Create(); try{$actual=([BitConverter]::ToString($sha.ComputeHash($all))).Replace('-','').ToLowerInvariant()}finally{$sha.Dispose()}; if($actual -ne $entry.sha){Remove-Item $tmp -Force; throw 'Updater integrity verification failed.'}; & $tmp (Get-Location).Path; $code=$LASTEXITCODE; Remove-Item $tmp -Force -ErrorAction SilentlyContinue; exit $code"
set "RESULT=%ERRORLEVEL%"

echo.
if not "%RESULT%"=="0" (
  echo The benchmark package update did not complete. Existing files were preserved or rolled back.
) else (
  echo Update process completed successfully.
)
echo.
pause
exit /b %RESULT%

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$TestRoot = Join-Path $Root ".upgrade-test"
$Zip = Join-Path $TestRoot "ollama-windows-amd64-0.40.26.zip"
$Extract = Join-Path $TestRoot "ollama-0.40.26"
$Models = Join-Path $TestRoot "models"
$PidFile = Join-Path $TestRoot "ollama.pid"
$Url = "https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-amd64.zip"
$ExpectedHash = "29af00634c3e9122d0c48bc4973b96b5a1fd62ce359b0a25043c36c522bfc891"
$Port = 11435

New-Item -ItemType Directory -Force -Path $TestRoot,$Models | Out-Null
$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) { throw "Port $Port is already in use. Candidate server was not started." }

if (-not (Test-Path $Zip)) {
    Write-Host "Downloading official Ollama 0.40.26 Windows x64 archive (about 1.8 GB)..."
    Invoke-WebRequest -Uri $Url -OutFile $Zip
}
$actual = (Get-FileHash -Path $Zip -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $ExpectedHash) { Remove-Item $Zip -Force; throw "Ollama archive SHA-256 mismatch. Download removed." }

$exe = Get-ChildItem -Path $Extract -Filter "ollama.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $exe) {
    if (Test-Path $Extract) { Remove-Item $Extract -Recurse -Force }
    Expand-Archive -Path $Zip -DestinationPath $Extract -Force
    $exe = Get-ChildItem -Path $Extract -Filter "ollama.exe" -Recurse | Select-Object -First 1
}
if (-not $exe) { throw "ollama.exe was not found in the verified archive." }

# These environment variables are scoped to this PowerShell process and its child processes.
$env:OLLAMA_MODELS = $Models
$env:OLLAMA_HOST = "127.0.0.1:$Port"
$env:OLLAMA_NO_CLOUD = "1"
$server = Start-Process -FilePath $exe.FullName -ArgumentList "serve" -WorkingDirectory $exe.DirectoryName -WindowStyle Hidden -PassThru
Set-Content -Path $PidFile -Value $server.Id -Encoding ASCII

try {
    $ready = $false
    for ($i=0; $i -lt 90; $i++) {
        Start-Sleep -Seconds 2
        try {
            $v = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/version" -TimeoutSec 3
            if ($v.version -eq "0.40.26") { $ready = $true; break }
        } catch {}
        if ($server.HasExited) { throw "Candidate Ollama process exited during startup." }
    }
    if (-not $ready) { throw "Candidate Ollama did not report version 0.40.26 on port $Port." }

    Write-Host "Candidate server verified. Pulling isolated baseline and candidate models..."
    & $exe.FullName pull qwen2.5:3b
    if ($LASTEXITCODE -ne 0) { throw "Could not pull qwen2.5:3b" }
    & $exe.FullName pull qwen2.5vl:3b
    if ($LASTEXITCODE -ne 0) { throw "Could not pull qwen2.5vl:3b" }
    & $exe.FullName pull qwen3.5:4b
    if ($LASTEXITCODE -ne 0) { throw "Could not pull qwen3.5:4b" }

    Write-Host ""
    Write-Host "PASS: isolated Ollama 0.40.26 is running on http://127.0.0.1:$Port"
    Write-Host "Its model store is: $Models"
    Write-Host "Now run run_comparison_windows.bat. Stop it later with stop_candidate_ollama.bat."
} catch {
    Write-Error $_
    if ($server -and -not $server.HasExited) { Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    exit 1
}

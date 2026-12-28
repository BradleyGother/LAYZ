param([Parameter(Mandatory=$true)][string]$InstallRoot)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-StrictMode -Version Latest

$Owner = 'BradleyGother'
$Repo = 'LAYZ'
$Branch = 'testing/5.5-compatibility-python314-ollama-qwen-vosk'
$ApiRoot = "https://api.github.com/repos/$Owner/$Repo"
$RawRoot = "https://raw.githubusercontent.com/$Owner/$Repo"
$PackageFiles = @(
    'compatibility/benchmark.py',
    'compatibility/gpu_benchmark.py',
    'compatibility/run_benchmark_windows.bat',
    'compatibility/run_gpu_benchmark_windows.bat',
    'compatibility/LOCAL-BENCHMARK.md'
)

function Get-GitBlobSha1([byte[]] $Bytes) {
    $Header = [System.Text.Encoding]::ASCII.GetBytes("blob $($Bytes.Length)" + [char]0)
    $Combined = New-Object byte[] ($Header.Length + $Bytes.Length)
    [Array]::Copy($Header, 0, $Combined, 0, $Header.Length)
    [Array]::Copy($Bytes, 0, $Combined, $Header.Length, $Bytes.Length)
    $Sha = [System.Security.Cryptography.SHA1]::Create()
    try {
        return ([BitConverter]::ToString($Sha.ComputeHash($Combined))).Replace('-', '').ToLowerInvariant()
    }
    finally {
        $Sha.Dispose()
    }
}

function Get-VerifiedFile([string] $Path, [string] $CommitSha, [hashtable] $TreeFiles, [string] $Destination) {
    if (-not $TreeFiles.ContainsKey($Path)) { throw "The approved testing branch does not contain $Path." }
    $ExpectedSha = [string]$TreeFiles[$Path].sha
    $Url = "$RawRoot/$CommitSha/$Path"
    Invoke-WebRequest -Uri $Url -OutFile $Destination -UseBasicParsing
    $Bytes = [System.IO.File]::ReadAllBytes($Destination)
    $ActualSha = Get-GitBlobSha1 $Bytes
    if ($ActualSha -ne $ExpectedSha) {
        throw "Git blob SHA-1 verification failed for $Path. Expected $ExpectedSha; received $ActualSha."
    }
    if ($Bytes.Length -eq 0) { throw "Downloaded file is empty: $Path" }
}

$PackageRoot = (Resolve-Path -LiteralPath $InstallRoot).Path
$StageRoot = Join-Path $env:TEMP ("LAZY_Benchmark_Update_" + [Guid]::NewGuid().ToString('N'))
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$BackupRoot = Join-Path $PackageRoot ".benchmark_update\backups\$Stamp"
$Originals = @{}
$Installed = New-Object System.Collections.Generic.List[string]
$Success = $false

try {
    Write-Host ''
    Write-Host 'LAZY benchmark package updater' -ForegroundColor Cyan
    Write-Host 'Checking the latest approved testing-branch files...'
    New-Item -ItemType Directory -Force -Path $StageRoot | Out-Null

    $Headers = @{ 'User-Agent' = 'LAZY-Benchmark-Updater'; 'Accept' = 'application/vnd.github+json' }
    $Branches = Invoke-RestMethod -Uri "$ApiRoot/branches?per_page=100" -Headers $Headers
    $BranchInfo = $Branches | Where-Object { $_.name -eq $Branch } | Select-Object -First 1
    if (-not $BranchInfo) { throw "Testing branch '$Branch' was not found on GitHub." }

    $CommitSha = [string]$BranchInfo.commit.sha
    $TreeSha = [string]$BranchInfo.commit.commit.tree.sha
    if (-not $CommitSha -or -not $TreeSha) { throw 'GitHub did not return the branch commit/tree identifiers.' }

    $Tree = Invoke-RestMethod -Uri "$ApiRoot/git/trees/$TreeSha?recursive=1" -Headers $Headers
    if ($Tree.truncated) { throw 'GitHub returned a truncated repository tree; refusing an incomplete update.' }
    $TreeFiles = @{}
    foreach ($Entry in $Tree.tree) {
        if ($Entry.type -eq 'blob') { $TreeFiles[[string]$Entry.path] = $Entry }
    }

    $StageFiles = @{}
    foreach ($RelativePath in $PackageFiles) {
        $StagePath = Join-Path $StageRoot ([IO.Path]::GetFileName($RelativePath))
        Write-Host "  Downloading and verifying $RelativePath"
        Get-VerifiedFile $RelativePath $CommitSha $TreeFiles $StagePath
        $StageFiles[$RelativePath] = $StagePath
    }

    $Python = Get-Command py -ErrorAction SilentlyContinue
    if (-not $Python) { throw 'The Python launcher (py) was not found. Install/repair Python before updating the benchmark scripts.' }
    $CompileArgs = @('-3', '-m', 'py_compile',
        $StageFiles['compatibility/benchmark.py'],
        $StageFiles['compatibility/gpu_benchmark.py'])
    & $Python.Source @CompileArgs
    if ($LASTEXITCODE -ne 0) { throw 'Python syntax validation failed. No package files have been replaced.' }

    foreach ($BatPath in @('compatibility/run_benchmark_windows.bat','compatibility/run_gpu_benchmark_windows.bat')) {
        $BatText = [System.IO.File]::ReadAllText($StageFiles[$BatPath])
        if ($BatText -notmatch '(?i)py\s+-3') { throw "Launcher validation failed: $BatPath does not contain the expected Python launcher command." }
    }

    Write-Host ''
    Write-Host "Verified source commit: $CommitSha" -ForegroundColor Green
    Write-Host 'Creating a rollback backup before installing files...'
    New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null

    foreach ($RelativePath in $PackageFiles) {
        $TargetPath = Join-Path $PackageRoot ([IO.Path]::GetFileName($RelativePath))
        $TargetDirectory = Split-Path -Parent $TargetPath
        New-Item -ItemType Directory -Force -Path $TargetDirectory | Out-Null

        if (Test-Path -LiteralPath $TargetPath -PathType Leaf) {
            $BackupPath = Join-Path $BackupRoot ([IO.Path]::GetFileName($RelativePath))
            Copy-Item -LiteralPath $TargetPath -Destination $BackupPath
            $Originals[$TargetPath] = $BackupPath
        }
        else {
            $Originals[$TargetPath] = $null
        }

        $ReplacementPath = Join-Path $TargetDirectory ('.' + [IO.Path]::GetFileName($TargetPath) + '.' + [Guid]::NewGuid().ToString('N') + '.new')
        Copy-Item -LiteralPath $StageFiles[$RelativePath] -Destination $ReplacementPath -Force
        $Installed.Add($TargetPath)
        Move-Item -LiteralPath $ReplacementPath -Destination $TargetPath -Force
    }

    $Success = $true
    Write-Host ''
    Write-Host 'Benchmark package updated successfully.' -ForegroundColor Green
    Write-Host "Installed source commit: $CommitSha"
    Write-Host "Rollback backup: $BackupRoot"
    Write-Host 'Your .env, .venv, models, Ollama installation, drivers and previous benchmark result reports were not changed.'
}
catch {
    Write-Host ''
    Write-Host "UPDATE FAILED: $($_.Exception.Message)" -ForegroundColor Red
    if ($Installed.Count -gt 0) {
        Write-Host 'Rolling back files changed during this update...' -ForegroundColor Yellow
        for ($RollbackIndex = $Installed.Count - 1; $RollbackIndex -ge 0; $RollbackIndex--) {
            $TargetPath = $Installed[$RollbackIndex]
            try {
                $BackupPath = $Originals[$TargetPath]
                if ($BackupPath -and (Test-Path -LiteralPath $BackupPath -PathType Leaf)) {
                    Copy-Item -LiteralPath $BackupPath -Destination $TargetPath -Force
                }
                elseif (Test-Path -LiteralPath $TargetPath -PathType Leaf) {
                    Remove-Item -LiteralPath $TargetPath -Force
                }
            }
            catch {
                Write-Host "ROLLBACK WARNING for $TargetPath : $($_.Exception.Message)" -ForegroundColor Red
            }
        }
    }
    Write-Host 'No dependency, model, driver or LAZY application upgrade was attempted.' -ForegroundColor Yellow
}
finally {
    if (Test-Path -LiteralPath $StageRoot) {
        Remove-Item -LiteralPath $StageRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if (-not $Success) { $global:LASTEXITCODE = 1; return }
$global:LASTEXITCODE = 0
return

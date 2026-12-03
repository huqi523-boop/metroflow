$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location -LiteralPath $repoRoot
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$snapshot = "D:\projects\5003\runtime\samples\metroflow-sample-latest76-2017-06-17-to-2017-08-31.sqlite3"
$stateDir = "D:\projects\5003\runtime\formal"
$reportDir = "D:\projects\5003\runtime\exports\migration-latest76-target"
$checkpoint = Join-Path $reportDir "migration-checkpoint.json"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Python environment not found: $python"
}
if (-not (Test-Path -LiteralPath $snapshot -PathType Leaf)) {
    throw "Latest-76-day snapshot not found: $snapshot"
}
if (-not (Test-Path -LiteralPath $checkpoint -PathType Leaf)) {
    throw "Migration checkpoint not found: $checkpoint"
}

Write-Host "Resume mode keeps completed tables and starts from the saved key."
$confirmation = Read-Host "Type RESUME to continue"
if ($confirmation -cne "RESUME") {
    throw "Resume was not confirmed"
}

$hostName = Read-Host "RDS address"
$database = Read-Host "Database [metroflow]"
if (-not $database) { $database = "metroflow" }
$userName = Read-Host "Database user [metroflow_app]"
if (-not $userName) { $userName = "metroflow_app" }
$sslMode = Read-Host "SSL mode [prefer]"
if (-not $sslMode) { $sslMode = "prefer" }
$securePassword = Read-Host "Database password" -AsSecureString

$passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
try {
    $env:PGPASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    $env:PGHOST = $hostName
    $env:PGPORT = "5432"
    $env:PGDATABASE = $database
    $env:PGUSER = $userName
    $env:PGSSLMODE = $sslMode
    $env:METROFLOW_STATE = $stateDir

    $succeeded = $false
    for ($attempt = 1; $attempt -le 12; $attempt++) {
        Write-Host "Resume attempt $attempt of 12"
        & $python -B -m postgres.B.cli `
            --state-dir $stateDir `
            --snapshot-file $snapshot `
            --report-dir $reportDir `
            --batch-size 2000 `
            --skip-files `
            --resume
        if ($LASTEXITCODE -eq 0) {
            $succeeded = $true
            break
        }
        Write-Host "Connection interrupted. Waiting 15 seconds before resuming from checkpoint..."
        Start-Sleep -Seconds 15
    }
    if (-not $succeeded) {
        throw "Latest-76-day resume failed after 12 attempts"
    }
}
finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
}

Write-Host "Latest-76-day resume completed. Report directory: $reportDir"

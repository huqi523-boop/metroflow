$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location -LiteralPath $repoRoot
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$snapshot = "D:\projects\5003\runtime\samples\metroflow-sample-latest76-2017-06-17-to-2017-08-31.sqlite3"
$stateDir = "D:\projects\5003\runtime\formal"
$persistRoot = "D:\projects\5003\runtime\durable"
$reportDir = "D:\projects\5003\runtime\exports\migration-latest76-target"
$checkpoint = Join-Path $reportDir "migration-checkpoint.json"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Python environment not found: $python"
}
if (-not (Test-Path -LiteralPath $snapshot -PathType Leaf)) {
    throw "Latest-76-day snapshot not found: $snapshot"
}
if (Test-Path -LiteralPath $checkpoint -PathType Leaf) {
    throw "Existing migration checkpoint found. Use resume_latest76.ps1 instead."
}

Write-Host "This run will clear all 23 current PostgreSQL tables before importing."
Write-Host "The target must contain no data that has not already been backed up."
$confirmation = Read-Host "Type RESET to continue"
if ($confirmation -cne "RESET") {
    throw "Reset was not confirmed"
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
    $env:METROFLOW_PERSIST_ROOT = $persistRoot

    & $python -B -m postgres.B.cli `
        --state-dir $stateDir `
        --snapshot-file $snapshot `
        --report-dir $reportDir `
        --batch-size 5000 `
        --skip-files `
        --resume `
        --reset-target
    if ($LASTEXITCODE -ne 0) {
        throw "Latest-76-day migration failed with exit code $LASTEXITCODE"
    }
}
finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
}

Write-Host "Latest-76-day migration completed. Report directory: $reportDir"

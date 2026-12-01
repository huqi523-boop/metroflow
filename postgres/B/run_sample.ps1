$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location -LiteralPath $repoRoot
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$sample = "D:\projects\5003\runtime\samples\metroflow-sample-2017-05-04.sqlite3"
$stateDir = "D:\projects\5003\runtime\formal"
$persistRoot = "D:\projects\5003\runtime\durable"
$reportDir = "D:\projects\5003\runtime\exports\migration-sample-target"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Python environment not found: $python"
}
if (-not (Test-Path -LiteralPath $sample -PathType Leaf)) {
    throw "Sample database not found: $sample"
}

$hostName = Read-Host "RDS address"
$database = Read-Host "Database [postgres]"
if (-not $database) { $database = "postgres" }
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
        --snapshot-file $sample `
        --report-dir $reportDir `
        --batch-size 1000 `
        --skip-files `
        --resume
    if ($LASTEXITCODE -ne 0) {
        throw "Sample migration failed with exit code $LASTEXITCODE"
    }
}
finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
}

Write-Host "Sample migration completed. Report directory: $reportDir"

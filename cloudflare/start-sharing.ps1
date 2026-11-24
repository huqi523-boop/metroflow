$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimePath = Join-Path $PSScriptRoot "runtime.json"
$logDirectory = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$serverPid = $null
try {
    Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/session" -TimeoutSec 4 | Out-Null
} catch {
    $python = (Get-Command python).Source
    $server = Start-Process -FilePath $python -ArgumentList @("app.py", "serve") -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDirectory "server.log") -RedirectStandardError (Join-Path $logDirectory "server-error.log")
    $serverPid = $server.Id
    Start-Sleep -Seconds 2
    Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/session" -TimeoutSec 8 | Out-Null
}
if (Test-Path -LiteralPath $runtimePath) {
    $existing = Get-Content -LiteralPath $runtimePath -Raw | ConvertFrom-Json
    $oldProcess = Get-Process -Id $existing.tunnel_pid -ErrorAction SilentlyContinue
    if ($oldProcess -and $oldProcess.Path -eq (Join-Path $PSScriptRoot "cloudflared.exe")) {
        Write-Output "Tunnel is already running."
        Write-Output $existing.origin
        return
    }
}
$tunnel = Start-Process -FilePath (Join-Path $PSScriptRoot "cloudflared.exe") -ArgumentList @("tunnel", "--url", "http://127.0.0.1:8765", "--protocol", "http2", "--no-autoupdate") -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDirectory "tunnel.log") -RedirectStandardError (Join-Path $logDirectory "tunnel-error.log")
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Seconds 2
    $text = (Get-Content -LiteralPath (Join-Path $logDirectory "tunnel-error.log") -Raw -ErrorAction SilentlyContinue) + (Get-Content -LiteralPath (Join-Path $logDirectory "tunnel.log") -Raw -ErrorAction SilentlyContinue)
    $match = [regex]::Match($text, "https://[a-z0-9-]+\.trycloudflare\.com")
    if ($match.Success) {
        @{
            origin = $match.Value
            tunnel_pid = $tunnel.Id
            tunnel_started = $tunnel.StartTime.ToUniversalTime().ToString("o")
            server_pid = $serverPid
        } | ConvertTo-Json | Set-Content -LiteralPath $runtimePath -Encoding utf8
        Write-Output $match.Value
        return
    }
    if ($tunnel.HasExited) {
        throw "Cloudflare Tunnel stopped. See cloudflare/logs/tunnel-error.log"
    }
}
throw "Tunnel startup timed out. See cloudflare/logs/tunnel-error.log"

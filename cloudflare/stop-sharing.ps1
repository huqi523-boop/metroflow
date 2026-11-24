$runtimePath = Join-Path $PSScriptRoot "runtime.json"
if (-not (Test-Path -LiteralPath $runtimePath)) {
    Write-Output "No sharing process recorded."
    return
}
$runtime = Get-Content -LiteralPath $runtimePath -Raw | ConvertFrom-Json
$tunnel = Get-Process -Id $runtime.tunnel_pid -ErrorAction SilentlyContinue
if ($tunnel -and $tunnel.Path -eq (Join-Path $PSScriptRoot "cloudflared.exe") -and $tunnel.StartTime.ToUniversalTime().ToString("o") -eq $runtime.tunnel_started) {
    Stop-Process -Id $tunnel.Id
    Write-Output "Public sharing stopped."
}

$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "start-sharing.ps1")
Push-Location $PSScriptRoot
try {
    node build.mjs
    if ($LASTEXITCODE -ne 0) { throw "Cloudflare build failed." }
    node node_modules/cf/bin/cf deploy --prebuilt --mode production
    if ($LASTEXITCODE -ne 0) { throw "Cloudflare publication failed." }
} finally {
    Pop-Location
}

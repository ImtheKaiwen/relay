# Copies the LOCAL vehicle model into this Windows user's Relay data folder.
# The model is not part of the app: its rights are not verified, so it stays on this machine.
#
# Run from your own PowerShell (not from inside another app), in the repository root:
#     powershell -ExecutionPolicy Bypass -File scripts\vehicle\install-local-vehicle.ps1
#     ... -Target app      # the installed Relay instead of the test build
#     ... -Remove          # take the model out again
param(
    [ValidateSet("test", "app")] [string] $Target = "test",
    [switch] $Remove
)
$ErrorActionPreference = "Stop"
$identifier = if ($Target -eq "app") { "app.relay.desktop" } else { "app.relay.csptest" }
$destination = Join-Path $env:APPDATA "$identifier\vehicle"
$files = "vehicle.glb", "vehicle.json"

if ($Remove) {
    foreach ($name in $files) {
        $path = Join-Path $destination $name
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
    }
    Write-Host "Model kaldırıldı: $destination"
    return
}

$source = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) ".local\vehicle"
foreach ($name in $files) {
    if (-not (Test-Path -LiteralPath (Join-Path $source $name))) {
        throw "Yerel model yok: $source\$name (önce scripts\vehicle\convert_bugatti.py ile üretin)"
    }
}
New-Item -ItemType Directory -Force -Path $destination | Out-Null
foreach ($name in $files) { Copy-Item -LiteralPath (Join-Path $source $name) -Destination $destination -Force }
Write-Host "Model kopyalandı: $destination"
Write-Host "Relay açıksa kapatıp yeniden açın."

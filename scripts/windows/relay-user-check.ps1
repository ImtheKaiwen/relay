# Read-only check of the REAL installed Relay. Run it from your own Windows PowerShell
# (Start menu), not from an agent or the Claude app: apps packaged as MSIX see a redirected,
# private copy of AppData.
#
# It changes nothing in Relay. It writes a report into <repo>\.local\reports\user-check\
# (git-ignored) and copies the task database (with its WAL files) and diagnostics log there.
# The database holds your task titles. API keys are not read.
$ErrorActionPreference = "Continue"
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$out = Join-Path $repo ".local\reports\user-check"
New-Item -ItemType Directory -Force $out | Out-Null
$data = Join-Path $env:APPDATA "app.relay.desktop"
$install = Join-Path $env:LOCALAPPDATA "Relay"
$report = New-Object System.Collections.Generic.List[string]

$report.Add("time: " + (Get-Date -Format s))
$report.Add("data dir: $data")
$report.Add("install dir: $install")

foreach ($file in "relay-desktop.exe", "relay-runtime\relay-runtime.exe") {
    $path = Join-Path $install $file
    if (Test-Path $path) {
        $item = Get-Item $path
        $hash = (Get-FileHash $path -Algorithm SHA256).Hash.ToLower()
        $report.Add("installed $file : $($item.LastWriteTime.ToString('s')) sha256=$hash")
    } else {
        $report.Add("installed $file : MISSING")
    }
}

Get-CimInstance Win32_Process -Filter "Name like 'relay%'" | ForEach-Object {
    $report.Add("process $($_.Name) pid=$($_.ProcessId) path=$($_.ExecutablePath)")
}

foreach ($name in "relay.db", "relay.db-wal", "relay.db-shm", "diagnostics.log") {
    $path = Join-Path $data $name
    if (-not (Test-Path $path)) { $report.Add("$name : not present"); continue }
    $item = Get-Item $path
    # Opening with no sharing fails if any process (the running Relay) has the file open.
    $held = "no"
    try { [System.IO.File]::Open($path, "Open", "Read", "None").Dispose() } catch { $held = "yes" }
    $report.Add("$name : $($item.Length) bytes, modified $($item.LastWriteTime.ToString('s')), open by a process: $held")
    try {
        $source = [System.IO.File]::Open($path, "Open", "Read", "ReadWrite, Delete")
        $target = [System.IO.File]::Create((Join-Path $out $name))
        $source.CopyTo($target); $target.Dispose(); $source.Dispose()
    } catch { $report.Add("$name : could not be copied ($($_.Exception.Message))") }
}

$report | Set-Content -Encoding utf8 (Join-Path $out "report.txt")
$report
Write-Host ""
Write-Host "Done. Report folder: $out"

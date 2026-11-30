<#
.SYNOPSIS
  Controlled install / run / uninstall / reinstall smoke test for the Relay NSIS installer (Windows, per-user).
.DESCRIPTION
  Never touches the network or any API key. Measures wall-clock time of each step and fails (exit 1) on:
  leftover files, registry key, Start Menu / Desktop shortcut, orphan sidecar process, or user data deleted by
  uninstall. The uninstaller is run with `_?=<dir>` so it executes in place and Start-Process -Wait really waits
  (without it NSIS copies itself to %TEMP% and the original process returns immediately).
.PARAMETER Installer
  Path to Relay_*_x64-setup.exe
.PARAMETER ProductName
  Product name and identifier of the installer under test. A separate test identity keeps a real
  Relay installation, its data and its stored key untouched.
.PARAMETER UpgradeFrom
  An older installer of the same identity: installed first, then upgraded in place.
.PARAMETER KeepRunningCheck
  Also start Relay.exe, then uninstall while it runs.
.PARAMETER CheckNoDebugPort
  Start the installed app with a WebView2 debugging switch in the environment and verify that the
  shipped build drops it. Starting the app reads the Windows credential of the current user: use it
  on a clean machine (CI), not next to a real Relay profile.
#>
param(
  [Parameter(Mandatory)][string]$Installer,
  [switch]$KeepRunningCheck,
  [switch]$ExpectBundledModel,
  [switch]$CheckNoDebugPort,
  [string]$ProductName = 'Relay',
  [string]$Identifier = 'app.relay.desktop',
  [string]$UpgradeFrom,
  [int]$StepTimeoutSec = 180
)
$ErrorActionPreference = 'Stop'
$installDir = Join-Path $env:LOCALAPPDATA $ProductName
$uninstKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$ProductName"
$lnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\$ProductName.lnk"
$desktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) "$ProductName.lnk"
$dataDir = Join-Path $env:APPDATA $Identifier
$failures = New-Object System.Collections.Generic.List[string]
function Fail($m) { Write-Host "FAIL: $m"; $failures.Add($m) }
function Step($name, [scriptblock]$body) {
  $sw = [Diagnostics.Stopwatch]::StartNew(); & $body; $sw.Stop()
  Write-Host ("{0}: {1:N1} s" -f $name, $sw.Elapsed.TotalSeconds); return $sw.Elapsed.TotalSeconds
}
function Run-Proc($file, $argList) {
  $p = Start-Process -FilePath $file -ArgumentList $argList -PassThru -WindowStyle Hidden
  if (-not $p.WaitForExit($StepTimeoutSec * 1000)) { $p.Kill(); Fail "timeout after $StepTimeoutSec s: $file"; return -1 }
  return $p.ExitCode
}
function Uninstall() {
  # Real-user path: NSIS copies the uninstaller to %TEMP% and the original returns at once, so
  # completion is detected by the install dir disappearing and the temp copy exiting.
  $u = Join-Path $installDir 'uninstall.exe'
  if (-not (Test-Path $u)) { return 0 }
  $ec = Run-Proc $u '/S'
  $deadline = (Get-Date).AddSeconds($StepTimeoutSec)
  while ((Get-Date) -lt $deadline) {
    $tempUn = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'Un_*' }
    if (-not (Test-Path $installDir) -and -not $tempUn) { return $ec }
    Start-Sleep -Milliseconds 500
  }
  Fail "uninstall did not finish within $StepTimeoutSec s"
  return -1
}
# The NSIS uninstaller removes the install dir BEFORE it removes shortcuts and registry keys, so
# "dir gone" is not "uninstall finished": poll the remaining artefacts instead of racing them.
function Wait-Gone([scriptblock]$StillThere, [int]$Seconds = 20) {
  $deadline = (Get-Date).AddSeconds($Seconds)
  while ((Get-Date) -lt $deadline) {
    if (-not (& $StillThere)) { return $true }
    Start-Sleep -Milliseconds 300
  }
  return -not (& $StillThere)
}
# Only processes of the installation under test: another Relay on this machine is not ours.
function Relay-Procs() { Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -in 'relay-desktop','relay-runtime' -and $_.Path -and $_.Path.StartsWith($installDir + '\', [StringComparison]::OrdinalIgnoreCase) } }

Write-Host "== precondition: remove any previous install"
if (Test-Path $installDir) { $null = Uninstall; Remove-Item $installDir -Recurse -Force -ErrorAction SilentlyContinue }
Remove-Item $lnk -ErrorAction SilentlyContinue

New-Item -ItemType Directory -Force $dataDir | Out-Null
Set-Content -Path (Join-Path $dataDir 'user-data-canary.txt') -Value 'must survive uninstall' -Encoding utf8

if ($UpgradeFrom) {
  Write-Host '== install the older version first'
  $ec = Run-Proc $UpgradeFrom "/S /D=$installDir"
  if ($ec -ne 0) { Fail "older install exit=$ec" }
  $before = (Get-ItemProperty $uninstKey).DisplayVersion
  Write-Host "installed version before upgrade: $before"
}

$t1 = Step 'install' { $script:ec = Run-Proc $Installer "/S /D=$installDir" }
if ($ec -ne 0) { Fail "install exit=$ec" }
if (-not (Test-Path (Join-Path $installDir 'relay-desktop.exe'))) { Fail 'relay-desktop.exe missing' }
if (-not (Test-Path (Join-Path $installDir 'relay-runtime\relay-runtime.exe'))) { Fail 'relay-runtime.exe missing' }
if (-not (Test-Path $uninstKey)) { Fail 'uninstall registry key missing after install' }
if (-not (Test-Path $lnk)) { Fail 'Start Menu shortcut missing after install' }
if (Test-Path $uninstKey) { Write-Host ("installed version: {0}" -f (Get-ItemProperty $uninstKey).DisplayVersion) }
if ($UpgradeFrom) {
  if ((Get-ItemProperty $uninstKey).DisplayVersion -eq $before) { Fail 'upgrade did not change the installed version' }
  if (-not (Test-Path (Join-Path $dataDir 'user-data-canary.txt'))) { Fail 'upgrade deleted user data' }
}
$modelDir = Join-Path $installDir 'models\emotion\ser_v5_runtime'
if ($ExpectBundledModel) {
  if (-not (Test-Path (Join-Path $modelDir 'models\model_emb_int8.onnx'))) { Fail 'bundled emotion model missing after install' }
  if (@(Get-ChildItem $installDir -Recurse -Filter 'python*.exe' -ErrorAction SilentlyContinue).Count -gt 0) { Fail 'a python.exe ships in the install dir' }
} elseif (Test-Path $modelDir) { Fail 'model-less installer unexpectedly contains the emotion model' }
$size = (Get-ChildItem $installDir -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("installed size: {0:N1} MiB" -f ($size / 1MB))

if ($CheckNoDebugPort) {
  Write-Host '== shipped build must not accept a WebView2 debugging switch'
  $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = '--remote-debugging-port=9341'
  $app = Start-Process (Join-Path $installDir 'relay-desktop.exe') -PassThru
  $env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = $null
  $views = @()
  $deadline = (Get-Date).AddSeconds(60)
  while ((Get-Date) -lt $deadline -and $views.Count -eq 0) {
    Start-Sleep -Milliseconds 700
    $views = @(Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" |
      Where-Object { $_.ParentProcessId -eq $app.Id })
  }
  if ($views.Count -eq 0) { Fail 'no WebView2 process appeared, the debugging check proves nothing' }
  Start-Sleep -Seconds 3
  if ($views | Where-Object { $_.CommandLine -match 'remote-debugging-port' }) { Fail 'WebView2 received the debugging switch' }
  if (Get-NetTCPConnection -LocalPort 9341 -State Listen -ErrorAction SilentlyContinue) { Fail 'debugging port 9341 is listening' }
  Write-Host ("webview processes checked: {0}" -f $views.Count)
  Stop-Process -Id $app.Id -Force -Confirm:$false
  $null = Wait-Gone { Relay-Procs }
}

if ($KeepRunningCheck) {
  Write-Host '== uninstall while the app is running'
  $app = Start-Process (Join-Path $installDir 'relay-desktop.exe') -PassThru
  # First launch after install can be slow (WebView2 profile creation): wait up to 40 s for BOTH processes.
  $deadline = (Get-Date).AddSeconds(40)
  while ((Get-Date) -lt $deadline -and @(Relay-Procs).Count -lt 2) { Start-Sleep -Milliseconds 500 }
  $names = (Relay-Procs | ForEach-Object Name) -join ','
  Write-Host ("running processes before uninstall: {0}" -f $names)
  if (-not ($names -match 'relay-desktop' -and $names -match 'relay-runtime')) { Fail 'app or sidecar did not start after install' }
}

$t2 = Step 'uninstall' { $script:ec = Uninstall }
if ($ec -ne 0) { Fail "uninstall exit=$ec" }
$null = Wait-Gone { (Test-Path $lnk) -or (Test-Path $uninstKey) }
if (Test-Path $installDir) {
  $left = (Get-ChildItem $installDir -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object).Count
  if ($left -gt 0) { Fail "install dir has $left leftover entries" }
}
if (Test-Path $uninstKey) { Fail 'uninstall registry key remains' }
if (Test-Path $lnk) { Fail 'Start Menu shortcut remains' }
if (Test-Path $desktopLnk) { Fail 'Desktop shortcut remains' }
if (Test-Path $modelDir) { Fail 'managed model files remain after uninstall' }
if (Relay-Procs) { Fail ('orphan processes: ' + ((Relay-Procs | ForEach-Object Name) -join ',')) }
if (-not (Test-Path (Join-Path $dataDir 'user-data-canary.txt'))) { Fail 'user data deleted by silent uninstall' }

$t3 = Step 'reinstall' { $script:ec = Run-Proc $Installer "/S /D=$installDir" }
if ($ec -ne 0) { Fail "reinstall exit=$ec" }
if (-not (Test-Path (Join-Path $installDir 'relay-desktop.exe'))) { Fail 'reinstall: relay-desktop.exe missing' }
$null = Uninstall
Remove-Item $installDir -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $dataDir 'user-data-canary.txt') -ErrorAction SilentlyContinue
if (-not (Wait-Gone { Test-Path $lnk })) { Fail 'shortcut remains after final uninstall' }

Write-Host ("SUMMARY install={0:N1}s uninstall={1:N1}s reinstall={2:N1}s failures={3}" -f $t1, $t2, $t3, $failures.Count)
if ($failures.Count -gt 0) { exit 1 }

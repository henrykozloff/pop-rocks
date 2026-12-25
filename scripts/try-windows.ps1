# Installs the Windows app the way a person would, opens it, asks its engine for sites and removes it again.
# Usage, after npm run package:win:  ./scripts/try-windows.ps1
$ErrorActionPreference = "Stop"
$setup = Get-Item dist/PopRocks-windows-*.exe
$folder = "$env:LOCALAPPDATA\Programs\Pop Rocks"
$log = "$env:APPDATA\Pop Rocks\poprocks.log"
$quiet = "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"

Rename-Item build build-away # someone else's PC doesn't have it either
Start-Process $setup.FullName $quiet -Wait
Start-Process "$folder\Pop Rocks.exe"
$answer = $null
$start = Get-Date
while (((Get-Date) - $start).TotalSeconds -lt 180) {
  try { $answer = Invoke-RestMethod http://127.0.0.1:47615/api/scout -TimeoutSec 30; break } catch { Start-Sleep 1 }
}
if (-not $answer.powered) {
  if (Test-Path $log) { Get-Content $log }
  throw "The app didn't answer"
}
"The app answers after $([int]((Get-Date) - $start).TotalSeconds) seconds"
if (Get-Process pop-rocks-engine | Where-Object MainWindowHandle -ne 0) { throw "The engine opened a window of its own" }

(Get-Process "Pop Rocks" | Where-Object MainWindowHandle -ne 0).CloseMainWindow() | Out-Null
foreach ($second in 1..20) {
  if (-not (Get-Process "Pop Rocks", pop-rocks-engine -ErrorAction SilentlyContinue)) { break }
  Start-Sleep 1
}
$left = Get-Process "Pop Rocks", pop-rocks-engine -ErrorAction SilentlyContinue
if ($left) { throw "Something kept running after the window closed: $($left | ForEach-Object { "$($_.Name) '$($_.MainWindowTitle)'" })" }
"Nothing keeps running after the window closes"

Start-Process "$folder\unins000.exe" $quiet -Wait
foreach ($second in 1..30) { if (Test-Path "$folder\Pop Rocks.exe") { Start-Sleep 1 } }
if (Test-Path "$folder\Pop Rocks.exe") { throw "It didn't come off" }
Rename-Item build-away build
"It comes off cleanly"

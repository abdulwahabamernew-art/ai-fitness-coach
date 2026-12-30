param(
    [int]$Port = 8010
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DesktopScript = Join-Path $ProjectRoot "desktop.py"
$PythonwExe = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $PythonwExe)) {
    $PythonwExe = "pythonw"
}

$env:COACH_PORT = "$Port"
Start-Process -FilePath $PythonwExe -ArgumentList "`"$DesktopScript`"" -WorkingDirectory $ProjectRoot -WindowStyle Hidden

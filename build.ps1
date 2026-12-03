# Build a portable one-directory FileHub for Windows.
# Requires Python 3.12+ with Tkinter, and PyInstaller installed offline if needed:
#   py -3.12 -m pip install --no-index --find-links <wheelhouse> pyinstaller
# The application itself never contacts the network.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$python = $null
foreach ($candidate in @("py -3.12", "py -3.13", "python")) {
    try {
        $ver = Invoke-Expression "$candidate -c `"import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')`""
        if ([version]$ver -ge [version]"3.12") {
            $python = $candidate
            break
        }
    } catch {
        continue
    }
}

if (-not $python) {
    Write-Error "Python 3.12 or newer is required to package FileHub."
}

Write-Host "Using $python"
& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Error @"
PyInstaller is not installed in that Python environment.
Install it from a local wheel on an air-gapped machine, for example:
  $python -m pip install --no-index --find-links .\wheels pyinstaller
Then re-run build.ps1.
"@
}

$dist = Join-Path $Root "dist\FileHub"
& $python -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name FileHub `
    --distpath (Join-Path $Root "dist") `
    --workpath (Join-Path $Root "build") `
    --add-data "assets;assets" `
    --hidden-import tkinter `
    --hidden-import sqlite3 `
    (Join-Path $Root "src\main.py")

if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller failed."
}

foreach ($folder in @("data", "backups", "logs", "assets")) {
    $target = Join-Path $dist $folder
    New-Item -ItemType Directory -Force -Path $target | Out-Null
}

Write-Host @"

Portable build created:
  $dist\FileHub.exe

Copy the entire FileHub folder (FileHub.exe + _internal + data/backups/logs/assets).
Do not run FileHub.exe from inside PyInstaller's temporary _MEI folder.
"@

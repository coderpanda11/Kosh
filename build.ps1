# Build a portable one-directory Kosh for Windows.
# Requires Python 3.11+ with Tkinter, and PyInstaller:
#   python -m pip install -r requirements.txt
# The application itself never contacts the network.
#
# PowerShell here-strings: the closing "@ must be at column 0.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Get-Python {
    $candidates = @(
        @{ Exe = "py"; Prefix = @("-3.12") },
        @{ Exe = "py"; Prefix = @("-3.13") },
        @{ Exe = "py"; Prefix = @("-3.11") },
        @{ Exe = "python"; Prefix = @() }
    )
    foreach ($item in $candidates) {
        try {
            $ver = & $item.Exe @($item.Prefix) -c "import sys; print('%d.%d' % (sys.version_info.major, sys.version_info.minor))"
            if (-not $ver) { continue }
            $ver = [string]$ver
            $ver = $ver.Trim()
            if ([version]$ver -ge [version]"3.11") {
                return $item
            }
        } catch {
            continue
        }
    }
    return $null
}

$python = Get-Python
if (-not $python) {
    Write-Error "Python 3.11 or newer is required to package Kosh."
}

Write-Host "Using $($python.Exe) $($python.Prefix -join ' ')"

& $python.Exe @($python.Prefix) -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Error @'
PyInstaller is not installed in that Python environment.
Install it from a local wheel on an air-gapped machine, for example:
python -m pip install --no-index --find-links .\wheels pyinstaller
Then re-run build.ps1.
'@
}

$src = Join-Path $Root "src"
$hidden = New-Object System.Collections.Generic.List[string]
Get-ChildItem -Path $src -Filter *.py -Recurse | ForEach-Object {
    if ($_.Name -eq "main.py") { return }
    $rel = $_.FullName.Substring($src.Length + 1)
    $mod = ($rel -replace '[\\/]', '.') -replace '\.py$', ''
    if ($mod.EndsWith(".__init__")) {
        $mod = $mod.Substring(0, $mod.Length - 9)
    }
    if ($mod) {
        $hidden.Add("--hidden-import=$mod")
    }
}

$dist = Join-Path $Root "dist\Kosh"
$pyiArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name", "Kosh",
    "--distpath", (Join-Path $Root "dist"),
    "--workpath", (Join-Path $Root "build"),
    "--paths", $src,
    "--add-data", "assets;assets",
    "--hidden-import", "tkinter",
    "--hidden-import", "sqlite3"
) + $hidden.ToArray() + @((Join-Path $Root "src\main.py"))

& $python.Exe @($python.Prefix) @pyiArgs

if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller failed."
}

foreach ($folder in @("data", "backups", "logs", "assets")) {
    $target = Join-Path $dist $folder
    New-Item -ItemType Directory -Force -Path $target | Out-Null
}
Copy-Item -Force -Path (Join-Path $Root "assets\*") -Destination (Join-Path $dist "assets")

Write-Host @"

Portable build created:
$dist\Kosh.exe

Copy the entire Kosh folder (Kosh.exe + _internal + data/backups/logs/assets).
Do not run Kosh.exe from inside PyInstaller's temporary _MEI folder.
"@

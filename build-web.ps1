# Build the independent WebView2 desktop application.
# Keep this script ASCII-only for Windows PowerShell 5.1.

$ErrorActionPreference = "Stop"
$python = "C:\Program Files\Python310\python.exe"
if (-not (Test-Path -LiteralPath $python)) { $python = "python" }

Set-Location $PSScriptRoot
$xlsFiles = @(Get-ChildItem -LiteralPath $PSScriptRoot -Filter "*.xls" -File)
if ($xlsFiles.Count -eq 0) { throw "Bird checklist .xls not found in $PSScriptRoot" }
if ($xlsFiles.Count -gt 1) { throw "Expected one bird checklist .xls, found $($xlsFiles.Count)" }

$frontend = Join-Path $PSScriptRoot "bird_app\frontend"
$exiftool = Join-Path $PSScriptRoot "resources\exiftool.exe"
$icon = Join-Path $PSScriptRoot "resources\fairy-pitta.ico"
$avilist = Join-Path $PSScriptRoot "resources\avilist-basic-33698-taxa.csv"
if (-not (Test-Path -LiteralPath $avilist)) { throw "AviList CSV not found in resources" }
if (-not (Test-Path -LiteralPath (Join-Path $frontend "index.html"))) {
    throw "Frontend entry not found in $frontend"
}
if (-not (Test-Path -LiteralPath $exiftool)) { throw "resources\exiftool.exe not found" }
if (-not (Test-Path -LiteralPath $icon)) { throw "resources\fairy-pitta.ico not found; run scripts\build-icon.py" }

$pyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--name", "BirdRecorderWeb",
    "--icon", $icon,
    "--distpath", (Join-Path $PSScriptRoot "dist"),
    "--workpath", (Join-Path $PSScriptRoot "build\BirdRecorderWeb"),
    "--specpath", $PSScriptRoot,
    "--collect-all", "webview",
    "--hidden-import", "pythonnet",
    "--hidden-import", "clr_loader",
    "--hidden-import", "proxy_tools",
    "--hidden-import", "bottle",
    "--hidden-import", "xlrd",
    "--hidden-import", "exifread",
    "--exclude-module", "PyQt5",
    "--exclude-module", "PyQt6",
    "--exclude-module", "PySide2",
    "--exclude-module", "PySide6",
    "--add-data", "$($xlsFiles[0].FullName);.",
    "--add-data", "$exiftool;.",
    "--add-data", "$icon;resources",
    "--add-data", "$avilist;resources",
    "--add-data", "$frontend;bird_app/frontend",
    "bird_app\desktop.py"
)

& $python @pyInstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

$output = Join-Path $PSScriptRoot "dist\BirdRecorderWeb.exe"
if (-not (Test-Path -LiteralPath $output)) { throw "PyInstaller reported success but $output is missing" }
Write-Host ("Built: " + $output)
Write-Host "The new application uses bird_records.db beside BirdRecorderWeb.exe."

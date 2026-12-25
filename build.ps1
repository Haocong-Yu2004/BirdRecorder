# Build BirdRecorder.exe (single file).
# Usage: powershell -ExecutionPolicy Bypass -File build.ps1
# Output: dist\BirdRecorder.exe  (bundles the bird checklist XLS and exiftool.exe)
# NOTE: keep this file ASCII-only: Windows PowerShell 5.1 reads .ps1 as ANSI, so
# non-ASCII literals (such as the Chinese XLS file name) would be corrupted.

$ErrorActionPreference = "Stop"
$python = "C:\Program Files\Python310\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

Set-Location $PSScriptRoot

$xls = Get-ChildItem -Path $PSScriptRoot -Filter "*.xls" | Select-Object -First 1
if (-not $xls) { throw "Bird checklist .xls not found in $PSScriptRoot" }
$exiftool = Join-Path $PSScriptRoot "resources\exiftool.exe"
$avilist = Join-Path $PSScriptRoot "resources\avilist-basic-33698-taxa.csv"
if (-not (Test-Path -LiteralPath $avilist)) { throw "AviList CSV not found in resources" }
if (-not (Test-Path $exiftool)) { throw "resources\exiftool.exe not found" }

& $python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name BirdRecorder `
    --hidden-import xlrd `
    --hidden-import exifread `
    --collect-data pypinyin `
    --add-data "$($xls.FullName);." `
    --add-data "$exiftool;." `
    --add-data "$avilist;resources" `
    bird_app/main.py

Write-Host ""
Write-Host ("Done: " + (Join-Path $PSScriptRoot 'dist\BirdRecorder.exe'))
Write-Host "Back up the old exe and bird_records.db before replacing them."

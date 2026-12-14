# Membangun GastroAnnotate versi Windows (folder portabel).
# Jalankan dari folder proyek:  powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python venv tidak ditemukan di $python. Buat dulu: python -m venv .venv"
}

& $python -m pip install --upgrade pyinstaller | Out-Host

if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }

& $python -m PyInstaller --noconfirm --clean packaging\gastroannotate.spec | Out-Host

$target = Join-Path $root "dist\GastroAnnotate"
if (-not (Test-Path $target)) {
    throw "Build gagal: folder dist\GastroAnnotate tidak ada."
}

$zip = Join-Path $root "dist\GastroAnnotate-windows.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -Path (Join-Path $target "*") -DestinationPath $zip

$size = [math]::Round((Get-ChildItem -Recurse $target | Measure-Object -Property Length -Sum).Sum / 1MB, 1)
Write-Host ""
Write-Host "Selesai. Folder portabel : $target"
Write-Host "Arsip zip              : $zip"
Write-Host "Ukuran folder          : $size MB"

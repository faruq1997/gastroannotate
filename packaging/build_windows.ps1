# Membangun GastroAnnotate versi Windows.
# Jalankan dari folder proyek:  powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
#
# Menghasilkan dua bentuk paket:
#   dist\GastroAnnotate-windows.zip  folder portabel, cepat dibuka
#   dist\GastroAnnotate.exe          satu berkas, praktis dibagikan
# Untuk membuat EXE satu berkas saja, pakai packaging\build_windows_onefile.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python venv tidak ditemukan di $python. Buat dulu: python -m venv .venv"
}

& $python -m pip install --upgrade pyinstaller | Out-Host

# Berhenti lebih awal bila paket inti belum terpasang. Tanpa pemeriksaan ini,
# PyInstaller tetap "berhasil" tetapi menghasilkan paket tanpa Qt.
& $python -c "from gastroannotate.brand import missing_requirements as m; h=m(); print('Paket belum terpasang:', ', '.join(h)) if h else print('Dependensi lengkap.'); raise SystemExit(1 if h else 0)"
if ($LASTEXITCODE -ne 0) {
    throw "Dependensi belum lengkap. Jalankan: $python -m pip install -e `".[dev]`""
}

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

# Lanjut membuat versi satu berkas. Dijalankan setelah build folder supaya
# keduanya tersedia dari satu perintah. Sisa build folder dibersihkan dulu
# agar EXE tidak memungut berkas lama.
foreach ($sisa in @("build\onefile", "dist\GastroAnnotate.exe")) {
    if (Test-Path $sisa) { Remove-Item -Recurse -Force $sisa }
}
& $python -m PyInstaller --noconfirm --clean `
    --workpath build\onefile --distpath dist `
    packaging\gastroannotate_onefile.spec | Out-Host

$exe = Join-Path $root "dist\GastroAnnotate.exe"
if (-not (Test-Path $exe)) {
    throw "Build gagal: berkas dist\GastroAnnotate.exe tidak ada."
}
$exeSize = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "EXE satu berkas        : $exe"
Write-Host "Ukuran EXE             : $exeSize MB"

# Membangun GastroAnnotate versi Windows sebagai satu berkas EXE.
# Jalankan dari folder proyek:  powershell -ExecutionPolicy Bypass -File packaging\build_windows_onefile.ps1
#
# Hasilnya dist\GastroAnnotate.exe saja. Cukup satu berkas untuk dibagikan,
# tanpa folder pendamping. Berbeda dengan build folder, isi program diekstrak
# ke folder sementara setiap kali dijalankan, jadi pembukaan pertama lebih
# lambat beberapa detik.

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

# Hanya bersihkan sisa build sebelumnya, bukan seluruh dist, supaya hasil build
# folder yang mungkin sudah ada tidak ikut terhapus.
foreach ($folder in @("build\onefile", "dist\GastroAnnotate.exe")) {
    if (Test-Path $folder) { Remove-Item -Recurse -Force $folder }
}

& $python -m PyInstaller --noconfirm --clean `
    --workpath build\onefile --distpath dist `
    packaging\gastroannotate_onefile.spec | Out-Host

$exe = Join-Path $root "dist\GastroAnnotate.exe"
if (-not (Test-Path $exe)) {
    throw "Build gagal: berkas dist\GastroAnnotate.exe tidak ada."
}

$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host ""
Write-Host "Selesai. Berkas tunggal : $exe"
Write-Host "Ukuran berkas          : $size MB"

# Memeriksa hasil build Windows sebelum diunggah.
# Jalankan dari folder proyek:  powershell -ExecutionPolicy Bypass -File packaging\periksa_paket.ps1
#
# Pemeriksaan ini ada karena satu build pernah selesai "berhasil" padahal EXE
# satu berkasnya tidak memuat Qt sama sekali, sehingga aplikasi tidak bisa
# dibuka. Ukuran berkas saja tidak cukup untuk menangkap hal seperti itu, jadi
# isi arsipnya dibaca langsung memakai PyInstaller.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python venv tidak ditemukan di $python."
}

$exe = Join-Path $root "dist\GastroAnnotate.exe"
$zip = Join-Path $root "dist\GastroAnnotate-windows.zip"
$folder = Join-Path $root "dist\GastroAnnotate"

foreach ($berkas in @($exe, $zip)) {
    if (-not (Test-Path $berkas)) { throw "Berkas hasil build tidak ada: $berkas" }
}
if (-not (Test-Path $folder)) { throw "Folder portabel tidak ada: $folder" }

$pemeriksa = @'
import sys
import zipfile
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

root = Path(sys.argv[1])
masalah = []


def periksa_arsip(label, path):
    reader = CArchiveReader(str(path))
    isi = list(reader.toc)
    pyz = list(reader.open_embedded_archive("PYZ.pyz").toc)
    qt = [n for n in isi if "qt6" in n.lower()]
    akar = {n.split(".")[0] for n in pyz}
    # OpenCV tidak masuk ke PYZ: isinya berupa paket berkas (cv2\cv2.pyd) yang
    # ikut lewat daftar binaries, jadi diperiksa dari daftar entri arsip.
    ada_cv2 = any(n.replace("\\", "/").split("/")[-1] == "cv2.pyd" for n in isi)
    print(
        f"{label}: {len(isi)} entri, Qt6 {len(qt)}, numpy {'numpy' in akar}, "
        f"cv2 {ada_cv2}"
    )
    if not qt:
        masalah.append(f"{label}: tidak memuat Qt6")
    if "numpy" not in akar:
        masalah.append(f"{label}: tidak memuat numpy")
    if not ada_cv2:
        masalah.append(f"{label}: tidak memuat cv2.pyd")
    if not any(n.endswith("manual.html") for n in isi):
        masalah.append(f"{label}: buku manual tidak ikut")


periksa_arsip("EXE satu berkas", root / "dist" / "GastroAnnotate.exe")

zip_path = root / "dist" / "GastroAnnotate-windows.zip"
with zipfile.ZipFile(zip_path) as arsip:
    nama = arsip.namelist()
print(f"Arsip zip: {len(nama)} berkas")
for wajib in ("Qt6Core.dll", "cv2.pyd", "manual.html", "GastroAnnotate.exe"):
    if not any(n.endswith(wajib) for n in nama):
        masalah.append(f"zip: tidak memuat {wajib}")

ukuran_exe = (root / "dist" / "GastroAnnotate.exe").stat().st_size
print(f"Ukuran EXE: {ukuran_exe / (1024 * 1024):.1f} MB")
if ukuran_exe < 30 * 1024 * 1024:
    masalah.append(f"EXE terlalu kecil ({ukuran_exe} byte), kemungkinan isinya tidak lengkap")

if masalah:
    for baris in masalah:
        print("MASALAH:", baris)
    raise SystemExit(1)

print("Isi paket lengkap.")
'@

$berkasPemeriksa = Join-Path $env:TEMP "periksa_paket_gastroannotate.py"
Set-Content -Path $berkasPemeriksa -Value $pemeriksa -Encoding utf8

& $python $berkasPemeriksa $root
if ($LASTEXITCODE -ne 0) {
    throw "Pemeriksaan isi paket gagal. Paket tidak boleh dirilis."
}

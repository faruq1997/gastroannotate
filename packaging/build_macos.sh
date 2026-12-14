#!/usr/bin/env bash
# Membangun GastroAnnotate versi macOS (.app di dalam .dmg).
# Harus dijalankan di macOS. PyInstaller tidak bisa membuat bundel macOS dari Linux atau Windows.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

python=".venv/bin/python"
if [ ! -x "$python" ]; then
  echo "Python venv tidak ditemukan di $python. Buat dulu: python3 -m venv .venv" >&2
  exit 1
fi

"$python" -m pip install --upgrade pyinstaller

# Berhenti lebih awal bila paket inti belum terpasang. Tanpa pemeriksaan ini,
# PyInstaller tetap "berhasil" tetapi menghasilkan bundel tanpa Qt.
if ! "$python" -c "from gastroannotate.brand import missing_requirements as m; h=m(); print('Paket belum terpasang:', ', '.join(h)) if h else print('Dependensi lengkap.'); raise SystemExit(1 if h else 0)"; then
  echo "Dependensi belum lengkap. Jalankan: $python -m pip install -e \".[dev]\"" >&2
  exit 1
fi

rm -rf build dist
"$python" -m PyInstaller --noconfirm --clean packaging/gastroannotate.spec

app="dist/GastroAnnotate.app"
if [ ! -d "$app" ]; then
  echo "Build gagal: $app tidak ada." >&2
  exit 1
fi

# Tanda tangan ad-hoc. Cukup untuk dipakai di mesin sendiri; untuk dibagikan
# tanpa peringatan Gatekeeper, gunakan sertifikat Apple dan notarization.
codesign --force --deep --sign - "$app" || true

dmg="dist/GastroAnnotate-macos.dmg"
rm -f "$dmg"
hdiutil create -volname "GastroAnnotate" -srcfolder "$app" -ov -format UDZO "$dmg"

size="$(du -sh "$app" | cut -f1)"
echo ""
echo "Selesai. Bundel aplikasi : $app"
echo "Arsip dmg               : $dmg"
echo "Ukuran bundel           : $size"

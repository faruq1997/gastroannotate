"""Pemeriksaan berkas pengemasan.

Tes ini menjaga dua hal yang pernah salah tanpa terlihat: daftar modul wajib
yang tidak ikut ke dalam paket, dan perintah build yang berbeda antara dua
berkas spec. Keduanya hanya ketahuan setelah paket dijalankan di mesin lain,
jadi diperiksa di sini.
"""

from __future__ import annotations

import ast
from pathlib import Path

from gastroannotate.brand import import_roots, missing_requirements

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
SPEC_FOLDER = PACKAGING / "gastroannotate.spec"
SPEC_ONEFILE = PACKAGING / "gastroannotate_onefile.spec"


def _baca(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_daftar_modul_wajib_memuat_qt_dan_numpy():
    wajib = import_roots()
    for nama in ("PySide6.QtWidgets", "PySide6.QtGui", "PySide6.QtCore"):
        assert nama in wajib
    assert "numpy" in wajib


def test_daftar_modul_wajib_tidak_memakai_nama_modul_cv2():
    """cv2 dicari lewat collect_all, bukan hiddenimports.

    PyInstaller berhenti dengan galat bila hidden import tidak bisa diimpor.
    Hal itu pernah membuat build CI gagal total hanya karena satu nama.
    """
    assert "cv2" not in import_roots()


def test_pemeriksa_kebutuhan_mengenali_paket_terpasang():
    assert missing_requirements() == []


def test_kedua_spec_memakai_modul_wajib():
    for spec in (SPEC_FOLDER, SPEC_ONEFILE):
        isi = _baca(spec)
        assert "from gastroannotate.brand import import_roots" in isi, spec.name
        assert "hiddenimports=HIDDEN_IMPORTS" in isi, spec.name


def test_daftar_buangan_sama_di_kedua_spec():
    def ambil(path: Path) -> set[str]:
        isi = _baca(path)
        for node in ast.walk(ast.parse(isi)):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "DROP_TOKENS":
                        return set(ast.literal_eval(node.value))
        raise AssertionError(f"DROP_TOKENS tidak ditemukan di {path.name}")

    assert ambil(SPEC_FOLDER) == ambil(SPEC_ONEFILE)


def test_skrip_bangun_windows_menghasilkan_dua_bentuk():
    isi = _baca(PACKAGING / "build_windows.ps1")
    assert "gastroannotate.spec" in isi
    assert "gastroannotate_onefile.spec" in isi
    assert "GastroAnnotate-windows.zip" in isi

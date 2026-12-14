"""Identitas aplikasi. Satu tempat untuk semua teks merek."""

APP_NAME = "GastroAnnotate"
APP_VERSION = "0.1.0"
APP_TAGLINE = "Pelabelan citra endoskopi gastrointestinal"
ORG_NAME = "Solid Innovation"
PROJECT_FAMILY = "Solid Innovation Project"

WINDOW_TITLE = f"{APP_NAME} {APP_VERSION}"


def import_roots() -> list[str]:
    """Paket yang wajib ikut ke paket PyInstaller.

    PyInstaller menelusuri impor dari skrip launcher. Impor Qt di aplikasi ini
    memakai bentuk `from PySide6.QtWidgets import ...`, dan penelusuran itu
    kadang tidak menemukan modul pihak ketiga sehingga hasil build bisa jadi
    EXE tanpa Qt sama sekali. Daftar ini dipakai kedua berkas spec lewat
    `hiddenimports` supaya isinya pasti ikut, apa pun hasil penelusuran.
    """
    return [
        "PySide6",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "numpy",
        "cv2",
    ]

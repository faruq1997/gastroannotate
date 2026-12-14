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

    Daftar ini sengaja tidak menyebut modul `cv2`. Nama paketnya
    `opencv-python-headless` tetapi modul yang diimpor bernama `cv2`, dan
    PyInstaller gagal keras bila diberi nama modul yang tidak bisa diimpor.
    Karena itu `cv2` dicari lewat paket distribusinya, bukan lewat nama modul.
    """
    return [
        "PySide6",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "numpy",
    ]


def missing_requirements() -> list[str]:
    """Paket wajib yang belum terpasang di lingkungan Python saat ini.

    Dipakai skrip build untuk berhenti lebih awal dengan pesan yang jelas,
    bukan menghasilkan paket setengah jadi yang baru ketahuan rusak setelah
    diunduh pengguna.
    """
    from importlib import metadata

    wajib = {
        "PySide6": "PySide6",
        "numpy": "numpy",
        "opencv-python-headless": "cv2",
    }
    hilang = []
    for nama_paket in wajib:
        try:
            metadata.distribution(nama_paket)
        except metadata.PackageNotFoundError:
            hilang.append(nama_paket)
    return hilang

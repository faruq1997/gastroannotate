# -*- mode: python ; coding: utf-8 -*-
"""Berkas spec PyInstaller untuk GastroAnnotate.

Dipakai dengan mode onedir (satu folder portabel), bukan onefile:
onedir lebih cepat dibuka dan merupakan syarat untuk bundel .app di macOS.
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(ROOT, "src")
LAUNCHER = os.path.join(SPECPATH, "launcher.py")

sys.path.insert(0, SRC)

from gastroannotate.brand import import_roots, missing_requirements  # noqa: E402

hilang = missing_requirements()
if hilang:
    raise SystemExit(
        "Paket belum terpasang: " + ", ".join(hilang)
        + ". Pasang dulu dengan: python -m pip install -e \".[dev]\""
    )

# Modul yang dipaksa ikut. Tanpa ini, penelusuran impor bisa melewatkan Qt
# dan menghasilkan EXE yang gagal dibuka (pernah terjadi di GitHub Actions).
HIDDEN_IMPORTS = import_roots()

# OpenCV butuh perlakuan khusus: modulnya bernama cv2 sedangkan paket
# distribusinya opencv-python-headless. collect_all mengambil modul, pustaka
# biner, dan berkas datanya sekaligus.
cv2_datas, cv2_binaries, cv2_hidden = collect_all("cv2")
HIDDEN_IMPORTS += cv2_hidden

EXCLUDES = [
    # Modul Qt yang tidak dipakai aplikasi ini. Membuangnya memotong ukuran
    # hasil build secara signifikan.
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtWebSockets",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuick3D",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtSpatialAudio",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtStateMachine",
    "PySide6.QtTest",
    "PySide6.QtHelp",
    "PySide6.QtDesigner",
    "PySide6.QtUiTools",
    "PySide6.QtSql",
    "PySide6.QtNetworkAuth",
    "PySide6.QtHttpServer",
    "PySide6.QtTextToSpeech",
    # Pustaka lain yang tidak dipakai saat runtime.
    "tkinter",
    "matplotlib",
    "PIL",
    "pytest",
    "ruff",
]

a = Analysis(
    [LAUNCHER],
    pathex=[SRC],
    binaries=cv2_binaries,
    datas=[(os.path.join(ROOT, "docs", "manual.html"), "docs")] + cv2_datas,
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

# PySide6 dan OpenCV tetap membawa beberapa berkas besar yang tidak dipakai
# aplikasi ini. Daftar ini sudah diuji dengan seluruh rangkaian tes tanpa
# berkas tersebut: videoio OpenCV hanya untuk video, QtQuick/Qml/Pdf/Network
# tidak pernah diimpor, dan opengl32sw hanya dipakai bila kanvas memakai
# viewport OpenGL, sedangkan kanvas di sini memakai raster.
DROP_TOKENS = (
    "opencv_videoio_ffmpeg",
    "opengl32sw",
    "qt6quick",
    "qt6qml",
    "qt6pdf",
    "qt6network",
    "/qml/",
    "translations",
)


def _keep(entry):
    label = entry[0].replace("\\", "/").lower()
    return not any(token in label for token in DROP_TOKENS)


a.binaries = [item for item in a.binaries if _keep(item)]
a.datas = [item for item in a.datas if _keep(item)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GastroAnnotate",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="GastroAnnotate",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="GastroAnnotate.app",
        icon=None,
        bundle_identifier="id.solidinnovation.gastroannotate",
        version="0.1.0",
        info_plist={
            "NSPrincipalClass": "NSApplication",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )

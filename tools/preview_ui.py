"""Pratinjau antarmuka dan tangkapan layar.

Menjalankan aplikasi dengan dataset sintetis, lalu menyimpan tangkapan layar
ke build/pratinjau/. Butuh sesi grafis: mode offscreen tidak memuat font
sistem dengan benar di sebagian mesin, sehingga teks tampil sebagai kotak.

    .\\.venv\\Scripts\\python.exe tools\\preview_ui.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from gastroannotate.core.annotation import Annotation, Shape  # noqa: E402
from gastroannotate.core.project import Project  # noqa: E402


def gambar_sintetis(path: Path, seed: int = 0) -> tuple[int, int]:
    """Citra uji buatan, bukan citra klinis. Hanya untuk memeriksa tampilan."""
    import cv2

    rng = np.random.default_rng(seed)
    height, width = 540, 720
    yy, xx = np.mgrid[0:height, 0:width]
    cx = width * (0.45 + 0.1 * rng.random())
    cy = height * (0.45 + 0.1 * rng.random())
    radial = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / width

    image = np.zeros((height, width, 3), dtype=np.float32)
    image[..., 0] = 118 + 62 * np.cos(radial * 5.2)
    image[..., 1] = 52 + 34 * np.cos(radial * 5.2 + 0.45)
    image[..., 2] = 58 + 30 * np.cos(radial * 5.2 + 0.9)

    for _ in range(14):
        start = (int(rng.integers(0, width)), int(rng.integers(0, height)))
        end = (
            start[0] + int(rng.integers(-160, 160)),
            start[1] + int(rng.integers(-160, 160)),
        )
        cv2.line(image, start, end, (48, 22, 26), thickness=int(rng.integers(1, 3)))

    mask = ((xx - cx) ** 2 / (94**2) + (yy - cy) ** 2 / (72**2)) <= 1
    image[mask] += np.array([48, 26, 30], dtype=np.float32)

    image = cv2.GaussianBlur(image, (5, 5), 0)
    image = np.clip(image, 0, 255).astype(np.uint8)
    ok, buffer = cv2.imencode(".png", image)
    if not ok:
        raise SystemExit("Gambar uji gagal dibuat")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buffer.tobytes())
    return width, height


def polygon_elips(cx: float, cy: float, rx: float, ry: float, jumlah: int = 14):
    sudut = np.linspace(0, 2 * np.pi, jumlah, endpoint=False)
    return [[float(cx + rx * np.cos(a)), float(cy + ry * np.sin(a))] for a in sudut]


def main() -> int:
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from gastroannotate.ui.mainwindow import MainWindow

    # Pengaturan sementara supaya pratinjau tidak menyentuh setelan pengguna.
    pengaturan = ROOT / "build" / "pratinjau-setelan"
    if pengaturan.exists():
        import shutil

        shutil.rmtree(pengaturan)

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(pengaturan),
    )

    app = QApplication(sys.argv)
    sementara = ROOT / "build" / "pratinjau-dataset"
    if sementara.exists():
        import shutil

        shutil.rmtree(sementara)

    for index in range(6):
        gambar_sintetis(sementara / "images" / f"frame_{index + 1:03d}.png", seed=index)

    project = Project.create(sementara, "Pratinjau Endoskopi")
    lebar, tinggi = 720, 540
    project.save_annotation(
        project.image_paths[0],
        Annotation(
            image_name=project.image_paths[0].name,
            width=lebar,
            height=tinggi,
            shapes=[
                Shape("polyp", "polygon", polygon_elips(lebar * 0.5, tinggi * 0.48, 94, 72)),
            ],
        ),
    )
    project.save_annotation(
        project.image_paths[1],
        Annotation(
            image_name=project.image_paths[1].name,
            width=lebar,
            height=tinggi,
            shapes=[
                Shape("polyp", "polygon", polygon_elips(lebar * 0.42, tinggi * 0.55, 80, 60)),
                Shape("instrumen", "rect", [[520, 60], [700, 210]]),
            ],
        ),
    )

    if "instrumen" not in project.class_names():
        from gastroannotate.core.project import AnnotationClass

        project.classes.append(AnnotationClass("instrumen", "#3F7EA6", True))
        project.save()

    window = MainWindow()
    window.resize(1440, 900)
    window.show()

    output = ROOT / "build" / "pratinjau"
    output.mkdir(parents=True, exist_ok=True)

    for tema in ("gelap", "terang"):
        window._apply_theme(tema, announce=False)
        for _ in range(4):
            app.processEvents()
            time.sleep(0.06)
        window.grab().save(str(output / f"selamat-datang-{tema}.png"))

    window.load_project(project)
    for tema in ("gelap", "terang"):
        window._apply_theme(tema, announce=False)
        window.open_index(1)
        for _ in range(6):
            app.processEvents()
            time.sleep(0.08)
        window.grab().save(str(output / f"jendela-{tema}.png"))

    window.close()
    print(f"Tangkapan layar disimpan di {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Pratinjau jendela AI Deteksi dengan balasan model tiruan.

Tidak ada jaringan di sini: balasan model dibuat sebagai data uji, lalu
disuntikkan ke jendela utama. Tujuannya hanya memotret antarmuka hasil
deteksi untuk dokumentasi, sekaligus membuktikan jalur kode UI bekerja
sampai ke kanvas.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen" if "--offscreen" in sys.argv else "windows")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from conftest import write_png  # noqa: E402
from gastroannotate.core.ai import AiSettings  # noqa: E402
from gastroannotate.core.annotation import Annotation, Shape  # noqa: E402
from gastroannotate.core.project import Project  # noqa: E402
from gastroannotate.ui.mainwindow import MainWindow  # noqa: E402

OUT = ROOT / "build" / "pratinjau-ai"

PAYLOAD = {
    "predictions": [
        {
            "class": "polyp",
            "confidence": 0.88,
            "points": [
                {"x": 168.0, "y": 196.0},
                {"x": 232.0, "y": 150.0},
                {"x": 312.0, "y": 176.0},
                {"x": 340.0, "y": 244.0},
                {"x": 296.0, "y": 306.0},
                {"x": 208.0, "y": 300.0},
                {"x": 158.0, "y": 250.0},
            ],
        },
        {
            "class": "polyp",
            "confidence": 0.64,
            "x": 470.0,
            "y": 130.0,
            "width": 96.0,
            "height": 74.0,
        },
    ]
}


def main() -> int:
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(OUT / "pengaturan")
    )
    app = QApplication.instance() or QApplication([])

    work = OUT / "proyek"
    images = work / "images"
    if work.exists():
        import shutil

        shutil.rmtree(work)
    for index in range(1, 7):
        write_png(images / f"frame_{index:03d}.png", height=380, width=620)
    project = Project.create(work, "Pratinjau AI")
    first = project.image_paths[0]
    project.save_annotation(
        first,
        Annotation(
            image_name=first.name,
            width=620,
            height=380,
            shapes=[Shape("polyp", "polygon", [[40, 40], [120, 40], [120, 110], [40, 110]])],
        ),
    )

    window = MainWindow()
    window.load_project(project)
    window._ai = AiSettings(api_key="kunci-tiruan", model_id="kvasir-seg-d0wwf/1")

    import gastroannotate.ui.mainwindow as module

    def fake_infer(image_path, settings, opener=None):
        from gastroannotate.core.ai import parse_predictions

        return parse_predictions(PAYLOAD, 620, 380)

    module.infer_image = fake_infer
    module.InfoDialog.exec = lambda self: 0
    window.detect_with_ai()

    window.resize(1360, 800)
    window.show()
    app.processEvents()
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "ai-deteksi.png"
    window.grab().save(str(target))
    print(f"tersimpan: {target}")
    print(f"objek setelah deteksi: {len(window._annotation.shapes)}")
    for shape in window._annotation.shapes:
        print(f"  {shape.label:8s} {shape.kind:8s} {len(shape.points):2d} titik")
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

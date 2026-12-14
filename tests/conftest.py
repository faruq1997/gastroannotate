"""Pemeriksaan bersama untuk pengujian."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gastroannotate.core.annotation import Annotation, Shape  # noqa: E402
from gastroannotate.core.project import Project  # noqa: E402


def write_png(path: Path, height: int = 64, width: int = 80) -> None:
    import cv2

    path.parent.mkdir(parents=True, exist_ok=True)
    image = np.zeros((height, width, 3), dtype=np.uint8)
    cv2.rectangle(image, (8, 8), (40, 32), (60, 90, 120), thickness=-1)
    ok, buffer = cv2.imencode(".png", image)
    assert ok
    path.write_bytes(buffer.tobytes())


@pytest.fixture(scope="session", autouse=True)
def isolated_settings(tmp_path_factory):
    """Arahkan QSettings ke folder sementara agar registry pengguna tidak tersentuh."""
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path_factory.mktemp("pengaturan")),
    )
    yield


@pytest.fixture(scope="session")
def qapp(isolated_settings):
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def project(tmp_path: Path) -> Project:
    images = tmp_path / "images"
    write_png(images / "gambar_1.png")
    write_png(images / "gambar_2.png")
    write_png(images / "gambar_10.png")
    project = Project.create(tmp_path, "Uji Coba")
    project.save_annotation(
        project.image_paths[0],
        Annotation(
            image_name="gambar_1.png",
            width=80,
            height=64,
            shapes=[
                Shape("polyp", "polygon", [[10, 10], [50, 10], [50, 30], [10, 30]]),
                Shape("polyp", "rect", [[20, 40], [60, 55]]),
            ],
        ),
    )
    return project

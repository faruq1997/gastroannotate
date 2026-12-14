"""Impor anotasi yang sudah ada: mask biner, dan berkas JSON LabelMe.

Impor mask memakai findContours + approxPolyDP, jadi mask Kvasir-SEG bisa
langsung dipakai sebagai polygon yang tinggal dikoreksi, bukan digambar ulang.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from .annotation import KIND_POLYGON, Shape
from .project import Project

ProgressFn = Callable[[int, int, str], bool]
SizeResolver = Callable[[Path], "tuple[int, int] | None"]

MASK_SUFFIXES = {".png", ".bmp", ".tif", ".tiff", ".jpg", ".jpeg"}


class ImportCancelled(Exception):
    """Impor dihentikan oleh pengguna."""


@dataclass
class MaskImportOptions:
    source: Path
    class_name: str
    replace: bool = False
    min_area: float = 24.0
    epsilon: float = 1.5
    invert: bool = False


@dataclass
class ImportReport:
    images: int = 0
    matched: int = 0
    shapes: int = 0
    missing: int = 0
    notes: list[str] = field(default_factory=list)


def _read_gray(path: Path) -> np.ndarray | None:
    import cv2

    try:
        buffer = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if buffer.size == 0:
        return None
    image = cv2.imdecode(buffer, cv2.IMREAD_GRAYSCALE)
    return image


def _index_masks(source: Path) -> dict[str, Path]:
    index: dict[str, Path] = {}
    if not source.is_dir():
        return index
    for entry in source.iterdir():
        if entry.is_file() and entry.suffix.lower() in MASK_SUFFIXES:
            index.setdefault(entry.stem, entry)
    return index


def mask_to_shapes(
    mask: np.ndarray,
    class_name: str,
    min_area: float = 24.0,
    epsilon: float = 1.5,
) -> list[Shape]:
    """Ubah mask biner menjadi polygon. Kontur kecil diabaikan."""
    import cv2

    binary = (mask > 127).astype(np.uint8) * 255
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    shapes: list[Shape] = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < min_area:
            continue
        approx = cv2.approxPolyDP(contour, float(max(epsilon, 0.1)), True)
        if len(approx) < 3:
            approx = cv2.approxPolyDP(contour, 0.1, True)
        if len(approx) < 3:
            continue
        points = [[float(point[0][0]), float(point[0][1])] for point in approx]
        shapes.append(Shape(label=class_name, kind=KIND_POLYGON, points=points))
    shapes.sort(key=lambda item: item.area(), reverse=True)
    return shapes


def import_masks(
    project: Project,
    options: MaskImportOptions,
    size_resolver: SizeResolver | None = None,
    progress: ProgressFn | None = None,
) -> ImportReport:
    report = ImportReport()
    masks = _index_masks(Path(options.source))
    if not masks:
        report.notes.append("Tidak ada berkas mask di folder sumber.")
        return report

    paths = project.image_paths
    total = len(paths)
    for index, image_path in enumerate(paths):
        if progress and not progress(index, total, f"Memeriksa {image_path.name}"):
            raise ImportCancelled()
        mask_path = masks.get(image_path.stem)
        if mask_path is None:
            report.missing += 1
            continue

        mask = _read_gray(mask_path)
        if mask is None:
            report.notes.append(f"Mask tidak terbaca: {mask_path.name}")
            continue
        if options.invert:
            mask = 255 - mask

        annotation = project.load_annotation(image_path)
        if not annotation.width or not annotation.height:
            if size_resolver is not None:
                size = size_resolver(image_path)
                if size:
                    annotation.width, annotation.height = size
        mask_height, mask_width = mask.shape[:2]
        if annotation.width and annotation.height and (
            mask_width != annotation.width or mask_height != annotation.height
        ):
            report.notes.append(
                f"{image_path.name}: ukuran mask {mask_width}x{mask_height} tidak sama "
                f"dengan gambar {annotation.width}x{annotation.height}, dilewati"
            )
            continue
        if not annotation.width or not annotation.height:
            annotation.width, annotation.height = int(mask_width), int(mask_height)

        shapes = mask_to_shapes(mask, options.class_name, options.min_area, options.epsilon)
        for shape in shapes:
            shape.clamp(annotation.width, annotation.height)
        report.matched += 1
        report.shapes += len(shapes)

        annotation.shapes = list(shapes) if options.replace else list(annotation.shapes) + shapes
        project.save_annotation(image_path, annotation)

    report.images = total
    return report

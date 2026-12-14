"""Ekspor anotasi ke format yang dipakai pelatihan model.

Hanya gambar yang sudah punya berkas anotasi yang ikut diekspor. Gambar tanpa
berkas anotasi berarti belum diperiksa, bukan berarti tidak ada objek, jadi
tidak dicampur diam-diam ke dataset latih.
"""

from __future__ import annotations

import csv
import json
import random
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

import numpy as np

from .annotation import KIND_RECT, Annotation, Shape
from .maskio import polygon_to_mask, rect_to_mask
from .project import Project

ProgressFn = Callable[[int, int, str], bool]
SizeResolver = Callable[[Path], "tuple[int, int] | None"]

SPLIT_NONE = "none"


class ExportCancelled(Exception):
    """Ekspor dihentikan oleh pengguna."""


@dataclass
class ExportOptions:
    dest: Path
    coco: bool = True
    yolo_det: bool = True
    yolo_seg: bool = False
    masks: bool = True
    manifest: bool = True
    split: str = SPLIT_NONE
    seed: int = 42


@dataclass
class ExportReport:
    dest: Path
    images: int = 0
    shapes: int = 0
    skipped: int = 0
    files: int = 0
    per_class: dict[str, int] = field(default_factory=dict)
    split_counts: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


@dataclass
class _Record:
    path: Path
    annotation: Annotation
    width: int
    height: int


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _write_png(path: Path, array: np.ndarray) -> None:
    """Tulis PNG lewat cv2.imencode supaya jalur non-ASCII tetap aman."""
    import cv2

    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buffer = cv2.imencode(".png", array)
    if not ok:
        raise OSError(f"PNG gagal dibuat: {path}")
    path.write_bytes(buffer.tobytes())


def _shape_points(shape: Shape) -> list[list[float]]:
    if shape.kind == KIND_RECT:
        return shape.rect_corners()
    return [[float(p[0]), float(p[1])] for p in shape.points]


def _normalize(value: float, span: float) -> float:
    if span <= 0:
        return 0.0
    return min(max(value / span, 0.0), 1.0)


def _class_index(project: Project, extra: list[str]) -> dict[str, int]:
    mapping = {name: index for index, name in enumerate(project.class_names())}
    for name in extra:
        if name not in mapping:
            mapping[name] = len(mapping)
    return mapping


def _split_assignments(
    records: list[_Record], split: str, seed: int
) -> dict[Path, str]:
    """Bagi gambar per kelompok: yang berisi objek dan yang kosong."""
    if split == SPLIT_NONE or not records:
        return {record.path: "all" for record in records}

    try:
        parts = [float(part) for part in split.replace("/", ":").split(":")]
        if len(parts) != 3:
            raise ValueError
        total = sum(parts)
        ratios = [part / total for part in parts]
    except (ValueError, ZeroDivisionError):
        ratios = [0.8, 0.1, 0.1]

    rng = random.Random(seed)
    groups: dict[bool, list[_Record]] = {True: [], False: []}
    for record in records:
        groups[bool(record.annotation.shapes)].append(record)

    assigned: dict[Path, str] = {}
    for key, items in groups.items():
        bucket = list(items)
        rng.shuffle(bucket)
        count = len(bucket)
        train_end = int(round(count * ratios[0]))
        val_end = train_end + int(round(count * ratios[1]))
        val_end = min(max(val_end, train_end), count)
        for position, record in enumerate(bucket):
            if position < train_end:
                assigned[record.path] = "train"
            elif position < val_end:
                assigned[record.path] = "val"
            else:
                assigned[record.path] = "test"
    return assigned


def _write_coco(dest: Path, project: Project, records: list[_Record], classes: dict[str, int]) -> int:
    images: list[dict] = []
    annotations: list[dict] = []
    next_id = 1

    for number, record in enumerate(records, start=1):
        images.append(
            {
                "id": number,
                "file_name": record.path.name,
                "width": record.width,
                "height": record.height,
            }
        )
        for shape in record.annotation.shapes:
            points = _shape_points(shape)
            if len(points) < 3:
                continue
            flat: list[float] = []
            for point in points:
                flat.extend((round(point[0], 2), round(point[1], 2)))
            x, y, w, h = shape.bbox_xywh()
            annotations.append(
                {
                    "id": next_id,
                    "image_id": number,
                    "category_id": classes.get(shape.label, 1) + 1,
                    "segmentation": [flat],
                    "area": round(shape.area(), 2),
                    "bbox": [round(x, 2), round(y, 2), round(w, 2), round(h, 2)],
                    "iscrowd": 0,
                }
            )
            next_id += 1

    categories = [
        {"id": index + 1, "name": name, "supercategory": project.name}
        for name, index in sorted(classes.items(), key=lambda item: item[1])
    ]
    payload = {
        "info": {
            "description": f"{project.name} (GastroAnnotate)",
            "date_created": date.today().isoformat(),
        },
        "licenses": [],
        "images": images,
        "annotations": annotations,
        "categories": categories,
    }
    path = dest / "coco" / "annotations.json"
    _write_text(path, json.dumps(payload, ensure_ascii=False, indent=1))
    return 1


def _yolo_line_det(shape: Shape, index: int, width: int, height: int) -> str:
    x, y, w, h = shape.bbox_xywh()
    return (
        f"{index} "
        f"{_normalize(x + w / 2, width):.6f} {_normalize(y + h / 2, height):.6f} "
        f"{_normalize(w, width):.6f} {_normalize(h, height):.6f}"
    )


def _yolo_line_seg(shape: Shape, index: int, width: int, height: int) -> str | None:
    points = _shape_points(shape)
    if len(points) < 3:
        return None
    parts = [str(index)]
    for point in points:
        parts.append(f"{_normalize(point[0], width):.6f}")
        parts.append(f"{_normalize(point[1], height):.6f}")
    return " ".join(parts)


def _write_yolo(
    dest: Path,
    project: Project,
    records: list[_Record],
    classes: dict[str, int],
    assignments: dict[Path, str],
    mode: str,
) -> int:
    root = dest / f"yolo_{mode}"
    images_root = root / "images"
    labels_root = root / "labels"
    written = 0

    for record in records:
        split = assignments.get(record.path, "all")
        target_image = images_root / split / record.path.name
        target_image.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(record.path, target_image)

        lines: list[str] = []
        for shape in record.annotation.shapes:
            index = classes.get(shape.label)
            if index is None:
                continue
            if mode == "deteksi":
                lines.append(_yolo_line_det(shape, index, record.width, record.height))
            else:
                line = _yolo_line_seg(shape, index, record.width, record.height)
                if line:
                    lines.append(line)
        _write_text(labels_root / split / f"{record.path.stem}.txt", "\n".join(lines))
        written += 1

    names = [name for name, _ in sorted(classes.items(), key=lambda item: item[1])]
    splits = sorted({assignments.get(record.path, "all") for record in records}) or ["all"]
    lines = ["path: .", "train: images/train"]
    if "val" in splits:
        lines.append("val: images/val")
    else:
        lines.append("# Tidak ada pembagian validasi, jadi val memakai train.")
        lines.append("val: images/train")
    if "test" in splits:
        lines.append("test: images/test")
    lines.append("names:")
    for index, name in enumerate(names):
        lines.append(f"  {index}: {name}")
    _write_text(root / "data.yaml", "\n".join(lines) + "\n")
    _write_text(root / "classes.txt", "\n".join(names) + "\n")
    return written * 2 + 2


def _write_masks(dest: Path, project: Project, records: list[_Record], classes: dict[str, int]) -> int:
    written = 0
    for record in records:
        semantic = np.zeros((record.height, record.width), dtype=np.uint8)
        instance = np.zeros((record.height, record.width), dtype=np.uint16)
        next_id = 1
        for shape in record.annotation.shapes:
            if shape.kind == KIND_RECT:
                mask = rect_to_mask(shape.points, record.height, record.width)
            else:
                mask = polygon_to_mask(shape.points, record.height, record.width)
            if not mask.any():
                continue
            index = classes.get(shape.label, 0) + 1
            semantic[mask] = min(index, 255)
            instance[mask] = next_id
            next_id += 1
        _write_png(dest / "mask_semantik" / f"{record.path.stem}.png", semantic)
        _write_png(dest / "mask_instance" / f"{record.path.stem}.png", instance)
        written += 1
    return written * 2


def _write_manifest(dest: Path, project: Project, records: list[_Record]) -> None:
    labels = project.class_names()
    header = ["berkas", "lebar", "tinggi", "jumlah_objek"] + [f"kelas:{name}" for name in labels]
    rows = []
    for record in records:
        counts = record.annotation.counts()
        row = [record.path.name, record.width, record.height, len(record.annotation.shapes)]
        row.extend(counts.get(name, 0) for name in labels)
        rows.append(row)
    path = dest / "manifest.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return 1


def export_project(
    project: Project,
    options: ExportOptions,
    size_resolver: SizeResolver | None = None,
    progress: ProgressFn | None = None,
) -> ExportReport:
    dest = Path(options.dest)
    dest.mkdir(parents=True, exist_ok=True)
    report = ExportReport(dest=dest)

    paths = project.image_paths
    total = len(paths)
    records: list[_Record] = []

    for index, image_path in enumerate(paths):
        if progress and not progress(index, total, f"Membaca {image_path.name}"):
            raise ExportCancelled()
        if not project.annotation_path(image_path).is_file():
            continue
        annotation = project.load_annotation(image_path)
        width, height = annotation.width, annotation.height
        if (not width or not height) and size_resolver is not None:
            size = size_resolver(image_path)
            if size:
                width, height = size
        if not width or not height:
            report.skipped += 1
            continue
        records.append(_Record(image_path, annotation, int(width), int(height)))

    if not records:
        report.notes.append("Tidak ada gambar teranotasi yang bisa diekspor.")
        return report

    extra_labels: list[str] = []
    for record in records:
        for shape in record.annotation.shapes:
            if shape.label not in project.class_names() and shape.label not in extra_labels:
                extra_labels.append(shape.label)
    if extra_labels:
        report.notes.append(
            "Label di luar daftar kelas ikut diekspor: " + ", ".join(extra_labels)
        )
    classes = _class_index(project, extra_labels)

    assignments = _split_assignments(records, options.split, options.seed)
    for split in assignments.values():
        report.split_counts[split] = report.split_counts.get(split, 0) + 1

    steps: list[str] = []
    if options.coco:
        steps.append("COCO")
    if options.yolo_det:
        steps.append("YOLO deteksi")
    if options.yolo_seg:
        steps.append("YOLO segmentasi")
    if options.masks:
        steps.append("Mask PNG")
    if options.manifest:
        steps.append("Manifest")

    step_total = max(len(steps), 1)
    written = 0
    for step_index, label in enumerate(steps):
        if progress and not progress(step_index, step_total * 2, f"Menulis {label}"):
            raise ExportCancelled()
        if label == "COCO":
            written += _write_coco(dest, project, records, classes)
        elif label == "YOLO deteksi":
            written += _write_yolo(dest, project, records, classes, assignments, "deteksi")
        elif label == "YOLO segmentasi":
            written += _write_yolo(dest, project, records, classes, assignments, "segmentasi")
        elif label == "Mask PNG":
            written += _write_masks(dest, project, records, classes)
        elif label == "Manifest":
            written += _write_manifest(dest, project, records)

    if options.split != SPLIT_NONE:
        for split in ("train", "val", "test"):
            names = [
                record.path.name
                for record in records
                if assignments.get(record.path) == split
            ]
            _write_text(dest / "pembagian" / f"{split}.txt", "\n".join(names) + ("\n" if names else ""))
            written += 1

    report.images = len(records)
    report.shapes = sum(len(record.annotation.shapes) for record in records)
    for record in records:
        for shape in record.annotation.shapes:
            report.per_class[shape.label] = report.per_class.get(shape.label, 0) + 1
    report.files = written
    return report

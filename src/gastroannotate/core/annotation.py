"""Berkas anotasi.

Format yang dipakai kompatibel dengan LabelMe: satu berkas JSON per gambar,
berisi daftar ``shapes`` dengan ``label``, ``points``, ``shape_type``.
Kunci tambahan milik GastroAnnotate ditaruh di kunci terpisah supaya LabelMe
tetap bisa membuka berkasnya, dan kunci asing yang sudah ada dipertahankan
saat menyimpan ulang.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

KIND_RECT = "rect"
KIND_POLYGON = "polygon"

KINDS = (KIND_RECT, KIND_POLYGON)

_KIND_TO_LABELME = {KIND_RECT: "rectangle", KIND_POLYGON: "polygon"}
_KIND_FROM_LABELME = {v: k for k, v in _KIND_TO_LABELME.items()}

_LABELME_KNOWN_KEYS = {
    "version",
    "flags",
    "shapes",
    "imagePath",
    "imageData",
    "imageHeight",
    "imageWidth",
}

#: Kunci milik aplikasi, ditulis di berkas anotasi.
EXTRA_KEY = "gastroannotate"


class AnnotationError(Exception):
    """Kegagalan membaca atau menulis berkas anotasi."""


def _pair(value: Any) -> list[float] | None:
    try:
        return [float(value[0]), float(value[1])]
    except (TypeError, ValueError, IndexError, KeyError):
        return None


def _shoelace(points: Iterable[Iterable[float]]) -> float:
    pts = list(points)
    total = 0.0
    count = len(pts)
    for index in range(count):
        x1, y1 = pts[index][0], pts[index][1]
        x2, y2 = pts[(index + 1) % count][0], pts[(index + 1) % count][1]
        total += x1 * y2 - x2 * y1
    return total / 2.0


@dataclass
class Shape:
    """Satu objek anotasi. Koordinat selalu dalam piksel gambar asli."""

    label: str
    kind: str = KIND_POLYGON
    points: list[list[float]] = field(default_factory=list)
    group_id: int | None = None

    def clone(self) -> "Shape":
        return Shape(self.label, self.kind, [list(p) for p in self.points], self.group_id)

    def bounds(self) -> tuple[float, float, float, float]:
        if not self.points:
            return 0.0, 0.0, 0.0, 0.0
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return min(xs), min(ys), max(xs), max(ys)

    def bbox_xywh(self) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = self.bounds()
        return x0, y0, abs(x1 - x0), abs(y1 - y0)

    def area(self) -> float:
        if self.kind == KIND_RECT:
            _, _, w, h = self.bbox_xywh()
            return w * h
        if len(self.points) < 3:
            return 0.0
        return abs(_shoelace(self.points))

    def is_valid(self) -> bool:
        if self.kind == KIND_RECT:
            return len(self.points) == 2 and self.area() >= 1.0
        return len(self.points) >= 3 and self.area() >= 1.0

    def normalize(self) -> None:
        """Rapikan urutan titik. Kotak disimpan sebagai dua sudut berlawanan."""
        if self.kind == KIND_RECT and len(self.points) >= 2:
            (x0, y0), (x1, y1) = self.points[0], self.points[1]
            self.points = [
                [min(x0, x1), min(y0, y1)],
                [max(x0, x1), max(y0, y1)],
            ]

    def clamp(self, width: float, height: float) -> None:
        for point in self.points:
            point[0] = min(max(point[0], 0.0), float(width))
            point[1] = min(max(point[1], 0.0), float(height))

    def translated(self, dx: float, dy: float) -> None:
        for point in self.points:
            point[0] += dx
            point[1] += dy

    def flat_points(self) -> list[float]:
        flat: list[float] = []
        for point in self.points:
            flat.extend((float(point[0]), float(point[1])))
        return flat

    def rect_corners(self) -> list[list[float]]:
        """Empat sudut untuk kotak, urut searah jarum jam dari kiri atas."""
        x0, y0, x1, y1 = self.bounds()
        return [
            [x0, y0],
            [x1, y0],
            [x1, y1],
            [x0, y1],
        ]


@dataclass
class Annotation:
    """Isi satu berkas anotasi."""

    image_name: str
    width: int
    height: int
    shapes: list[Shape] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def clone_shapes(self) -> list[Shape]:
        return [shape.clone() for shape in self.shapes]

    def counts(self) -> dict[str, int]:
        result: dict[str, int] = {}
        for shape in self.shapes:
            result[shape.label] = result.get(shape.label, 0) + 1
        return result


def shape_from_dict(raw: Any) -> Shape | None:
    if not isinstance(raw, dict):
        return None
    label = raw.get("label")
    if not isinstance(label, str) or not label:
        return None

    kind = _KIND_FROM_LABELME.get(str(raw.get("shape_type", "")))
    if kind is None:
        # Tipe yang tidak dikenal (circle, line, point) tetap dibaca sebagai
        # poligon bila punya cukup titik, selain itu dilewati.
        kind = KIND_POLYGON

    raw_points = raw.get("points")
    if not isinstance(raw_points, list):
        return None

    points: list[list[float]] = []
    for item in raw_points:
        pair = _pair(item)
        if pair is not None:
            points.append(pair)

    if kind == KIND_RECT:
        if len(points) < 2:
            return None
        points = points[:2]
    elif len(points) < 2:
        return None

    group_id = raw.get("group_id")
    if not isinstance(group_id, int):
        group_id = None

    return Shape(label=label, kind=kind, points=points, group_id=group_id)


def shape_to_dict(shape: Shape) -> dict[str, Any]:
    return {
        "label": shape.label,
        "points": [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in shape.points],
        "group_id": shape.group_id,
        "shape_type": _KIND_TO_LABELME.get(shape.kind, "polygon"),
        "flags": {},
    }


def load_annotation(path: Path, width: int = 0, height: int = 0) -> Annotation:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Annotation(image_name=path.stem, width=width, height=height)
    except (OSError, json.JSONDecodeError) as exc:
        raise AnnotationError(f"Berkas anotasi tidak dapat dibaca: {path.name} ({exc})") from exc

    if not isinstance(raw, dict):
        raise AnnotationError(f"Berkas anotasi tidak berisi objek JSON: {path.name}")

    shapes: list[Shape] = []
    for item in raw.get("shapes") or []:
        shape = shape_from_dict(item)
        if shape is not None:
            shapes.append(shape)

    extra = {key: value for key, value in raw.items() if key not in _LABELME_KNOWN_KEYS}

    image_height = raw.get("imageHeight")
    image_width = raw.get("imageWidth")
    return Annotation(
        image_name=str(raw.get("imagePath") or path.stem),
        width=int(image_width) if isinstance(image_width, int) and image_width else width,
        height=int(image_height) if isinstance(image_height, int) and image_height else height,
        shapes=shapes,
        extra=extra,
    )


def save_annotation(path: Path, annotation: Annotation) -> None:
    path = Path(path)
    payload: dict[str, Any] = dict(annotation.extra)
    payload.update(
        {
            "version": "5.2.1",
            "flags": {},
            "shapes": [shape_to_dict(shape) for shape in annotation.shapes],
            "imagePath": annotation.image_name,
            "imageData": None,
            "imageHeight": int(annotation.height),
            "imageWidth": int(annotation.width),
            EXTRA_KEY: {"format": 1, "app": "GastroAnnotate"},
        }
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=1)

    descriptor, temp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except OSError as exc:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise AnnotationError(f"Anotasi gagal disimpan: {path.name} ({exc})") from exc

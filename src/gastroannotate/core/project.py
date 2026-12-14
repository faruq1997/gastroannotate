"""Model proyek: satu folder berisi gambar dan berkas anotasi.

Struktur folder yang dipakai:

    proyek/
      project.json
      images/
      annotations/

``project.json`` boleh disunting manual. Kunci dipertahankan apa adanya saat
aplikasi menyimpan ulang, jadi komentar atau tambahan pengguna tidak hilang.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .annotation import Annotation, AnnotationError, load_annotation, save_annotation

PROJECT_FILE = "project.json"
FORMAT_VERSION = 1

IMAGE_SUFFIXES = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
}

_DEFAULT_COLOR = "#7C8A85"

#: Kelas awal saat proyek baru dibuat. Kvasir-SEG hanya berisi polip, jadi
#: satu kelas adalah titik mulai yang jujur, bukan daftar karangan.
DEFAULT_CLASSES = [
    {"nama": "polyp", "warna": "#E0654F", "instance": True},
]


class ProjectError(Exception):
    """Kegagalan membuka atau membuat proyek."""


def natural_key(path: Path | str) -> tuple:
    """Urutkan nama berkas secara alami: gambar_2 sebelum gambar_10."""
    text = Path(path).name.lower()
    parts = re.split(r"(\d+)", text)
    return tuple(int(part) if part.isdigit() else part for part in parts)


@dataclass
class AnnotationClass:
    name: str
    color: str = _DEFAULT_COLOR
    instance: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {"nama": self.name, "warna": self.color, "instance": bool(self.instance)}

    @classmethod
    def from_dict(cls, raw: Any) -> "AnnotationClass | None":
        if not isinstance(raw, dict):
            return None
        name = raw.get("nama") or raw.get("name")
        if not isinstance(name, str) or not name.strip():
            return None
        color = raw.get("warna") or raw.get("color") or _DEFAULT_COLOR
        instance = raw.get("instance", True)
        return cls(name=name.strip(), color=str(color), instance=bool(instance))


@dataclass
class ProjectStats:
    images: int = 0
    annotated: int = 0
    empty: int = 0
    shapes: int = 0
    per_class: dict[str, int] = field(default_factory=dict)

    @property
    def remaining(self) -> int:
        return max(self.images - self.annotated, 0)


class Project:
    def __init__(
        self,
        root: Path,
        name: str,
        classes: list[AnnotationClass],
        images_folder: str = "images",
        annotations_folder: str = "annotations",
        raw: dict[str, Any] | None = None,
    ) -> None:
        self.root = Path(root)
        self.name = name
        if classes:
            self.classes = classes
        else:
            fallback = AnnotationClass.from_dict(DEFAULT_CLASSES[0])
            self.classes = [fallback] if fallback is not None else [AnnotationClass("polyp")]
        self.images_folder = images_folder
        self.annotations_folder = annotations_folder
        self._raw = dict(raw or {})
        self._images: list[Path] = []
        self.refresh_images()

    # ------------------------------------------------------------------ lokasi

    @property
    def images_dir(self) -> Path:
        if self.images_folder in ("", "."):
            return self.root
        return self.root / self.images_folder

    @property
    def annotations_dir(self) -> Path:
        return self.root / self.annotations_folder

    @property
    def project_file(self) -> Path:
        return self.root / PROJECT_FILE

    @property
    def image_paths(self) -> list[Path]:
        return self._images

    def refresh_images(self) -> list[Path]:
        folder = self.images_dir
        found: list[Path] = []
        if folder.is_dir():
            for entry in folder.iterdir():
                if entry.is_file() and entry.suffix.lower() in IMAGE_SUFFIXES:
                    found.append(entry)
        found.sort(key=natural_key)
        self._images = found
        return found

    def index_of(self, path: Path) -> int:
        try:
            return self._images.index(Path(path))
        except ValueError:
            return -1

    # ---------------------------------------------------------------- anotasi

    def annotation_path(self, image_path: Path) -> Path:
        return self.annotations_dir / f"{Path(image_path).stem}.json"

    def has_annotation(self, image_path: Path) -> bool:
        return self.annotation_path(image_path).is_file()

    def load_annotation(self, image_path: Path, width: int = 0, height: int = 0) -> Annotation:
        path = self.annotation_path(image_path)
        annotation = load_annotation(path, width=width, height=height)
        annotation.image_name = Path(image_path).name
        if not annotation.width:
            annotation.width = width
        if not annotation.height:
            annotation.height = height
        return annotation

    def save_annotation(self, image_path: Path, annotation: Annotation) -> None:
        save_annotation(self.annotation_path(image_path), annotation)

    # ------------------------------------------------------------------- kelas

    def class_names(self) -> list[str]:
        return [item.name for item in self.classes]

    def find_class(self, name: str) -> AnnotationClass | None:
        for item in self.classes:
            if item.name == name:
                return item
        return None

    def color_for(self, label: str) -> str:
        item = self.find_class(label)
        return item.color if item else _DEFAULT_COLOR

    # ------------------------------------------------------------------ disk

    def as_dict(self) -> dict[str, Any]:
        payload = dict(self._raw)
        payload.update(
            {
                "aplikasi": "GastroAnnotate",
                "versi_format": FORMAT_VERSION,
                "nama_proyek": self.name,
                "folder_gambar": self.images_folder,
                "folder_anotasi": self.annotations_folder,
                "kelas": [item.as_dict() for item in self.classes],
            }
        )
        return payload

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.as_dict(), ensure_ascii=False, indent=2) + "\n"
        descriptor, temp_name = tempfile.mkstemp(dir=str(self.root), prefix=".project-", suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.project_file)
        except OSError as exc:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise ProjectError(f"Proyek gagal disimpan: {exc}") from exc

    # ------------------------------------------------------------------ pabrik

    @classmethod
    def create(cls, root: Path, name: str | None = None) -> "Project":
        root = Path(root)
        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ProjectError(f"Folder proyek tidak dapat dibuat: {exc}") from exc

        if name is None:
            name = root.name or "Proyek Tanpa Nama"

        # Pakai folder images/ kalau sudah ada isinya. Kalau gambarnya
        # berserakan langsung di folder proyek, pakai folder itu.
        candidate = root / "images"
        images_folder = "images"
        if candidate.is_dir() and any(
            entry.suffix.lower() in IMAGE_SUFFIXES for entry in candidate.iterdir() if entry.is_file()
        ):
            images_folder = "images"
        elif any(entry.suffix.lower() in IMAGE_SUFFIXES for entry in root.iterdir() if entry.is_file()):
            images_folder = "."
        else:
            candidate.mkdir(parents=True, exist_ok=True)

        (root / "annotations").mkdir(parents=True, exist_ok=True)

        classes = [AnnotationClass.from_dict(item) for item in DEFAULT_CLASSES]
        project = cls(
            root=root,
            name=name.strip() or "Proyek Tanpa Nama",
            classes=[item for item in classes if item is not None],
            images_folder=images_folder,
            annotations_folder="annotations",
        )
        project.save()
        return project

    @classmethod
    def load(cls, root: Path) -> "Project":
        root = Path(root)
        project_file = root / PROJECT_FILE
        if not project_file.is_file():
            raise ProjectError(
                f"Folder ini belum berisi {PROJECT_FILE}. Buat proyek baru terlebih dahulu."
            )
        try:
            raw = json.loads(project_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError(f"{PROJECT_FILE} tidak dapat dibaca: {exc}") from exc
        if not isinstance(raw, dict):
            raise ProjectError(f"{PROJECT_FILE} harus berisi objek JSON.")

        classes: list[AnnotationClass] = []
        for item in raw.get("kelas") or []:
            parsed = AnnotationClass.from_dict(item)
            if parsed is not None and not any(existing.name == parsed.name for existing in classes):
                classes.append(parsed)
        if not classes:
            fallback = AnnotationClass.from_dict(DEFAULT_CLASSES[0])
            if fallback is not None:
                classes.append(fallback)

        name = raw.get("nama_proyek") or root.name or "Proyek Tanpa Nama"
        images_folder = str(raw.get("folder_gambar") or "images")
        annotations_folder = str(raw.get("folder_anotasi") or "annotations")

        project = cls(
            root=root,
            name=str(name),
            classes=classes,
            images_folder=images_folder,
            annotations_folder=annotations_folder,
            raw=raw,
        )
        project.annotations_dir.mkdir(parents=True, exist_ok=True)
        return project

    # ---------------------------------------------------------------- statistik

    def stats(self) -> ProjectStats:
        result = ProjectStats(images=len(self._images))
        for image_path in self._images:
            if not self.has_annotation(image_path):
                continue
            try:
                annotation = load_annotation(self.annotation_path(image_path))
            except AnnotationError:
                continue
            result.annotated += 1
            if not annotation.shapes:
                result.empty += 1
            for shape in annotation.shapes:
                result.shapes += 1
                result.per_class[shape.label] = result.per_class.get(shape.label, 0) + 1
        return result

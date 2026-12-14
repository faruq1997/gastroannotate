from pathlib import Path

import numpy as np

from gastroannotate.core.annotation import Annotation
from gastroannotate.core.project import AnnotationClass


def _write_png(path: Path) -> None:
    import cv2

    path.parent.mkdir(parents=True, exist_ok=True)
    image = np.zeros((40, 52, 3), dtype=np.uint8)
    ok, buffer = cv2.imencode(".png", image)
    assert ok
    path.write_bytes(buffer.tobytes())


def test_images_are_sorted_naturally(project):
    names = [path.name for path in project.image_paths]
    assert names == ["gambar_1.png", "gambar_2.png", "gambar_10.png"]


def test_stats_ignore_annotations_for_missing_images(project):
    stale = project.annotations_dir / "sudah_dihapus.json"
    stale.write_text("{}", encoding="utf-8")
    stats = project.stats()
    assert stats.images == 3
    assert stats.annotated == 1
    assert stats.shapes == 2
    assert stats.remaining == 2


def test_stats_count_empty_annotation(project):
    project.save_annotation(
        project.image_paths[1], Annotation(image_name="gambar_2.png", width=80, height=64)
    )
    stats = project.stats()
    assert stats.annotated == 2
    assert stats.empty == 1


def test_create_uses_root_folder_when_images_sit_there(tmp_path):
    from gastroannotate.core.project import Project

    _write_png(tmp_path / "akr.png")
    project = Project.create(tmp_path)
    assert project.images_folder == "."
    assert [path.name for path in project.image_paths] == ["akr.png"]


def test_color_for_unknown_label_uses_grey(project):
    assert project.color_for("tidak-ada") == "#7C8A85"
    project.classes.append(AnnotationClass("darah", "#8C3B3B"))
    assert project.color_for("darah") == "#8C3B3B"


def test_duplicate_class_names_are_dropped_on_load(project):
    from gastroannotate.core.project import Project

    project.classes.append(AnnotationClass("polyp", "#000000"))
    project.save()
    reloaded = Project.load(project.root)
    assert reloaded.class_names() == ["polyp"]

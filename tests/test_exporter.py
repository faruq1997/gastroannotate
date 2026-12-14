import csv
import json

import numpy as np

from gastroannotate.core.annotation import Annotation, Shape
from gastroannotate.core.exporter import ExportOptions, export_project


def test_export_coco_yolo_and_masks(project, tmp_path):
    dest = tmp_path / "keluaran"
    options = ExportOptions(dest=dest, coco=True, yolo_det=True, masks=True, manifest=True)
    report = export_project(project, options)

    assert report.images == 1
    assert report.shapes == 2
    assert report.skipped == 0

    coco = json.loads((dest / "coco" / "annotations.json").read_text(encoding="utf-8"))
    assert len(coco["images"]) == 1
    assert len(coco["annotations"]) == 2
    assert coco["categories"][0]["name"] == "polyp"
    assert all(len(item["segmentation"][0]) >= 8 for item in coco["annotations"])
    assert coco["annotations"][0]["bbox"][2] > 0

    labels = dest / "yolo_deteksi" / "labels" / "all" / "gambar_1.txt"
    lines = [line for line in labels.read_text(encoding="utf-8").splitlines() if line]
    assert len(lines) == 2
    for line in lines:
        parts = line.split()
        assert len(parts) == 5
        assert all(0.0 <= float(value) <= 1.0 for value in parts[1:])

    assert (dest / "yolo_deteksi" / "images" / "all" / "gambar_1.png").is_file()
    yaml_text = (dest / "yolo_deteksi" / "data.yaml").read_text(encoding="utf-8")
    assert "names:" in yaml_text
    assert "0: polyp" in yaml_text
    assert "path: ." in yaml_text
    assert report.files == sum(1 for item in dest.rglob("*") if item.is_file())

    semantic_path = dest / "mask_semantik" / "gambar_1.png"
    instance_path = dest / "mask_instance" / "gambar_1.png"
    assert semantic_path.is_file()
    assert instance_path.is_file()

    import cv2

    semantic = cv2.imdecode(np.fromfile(str(semantic_path), dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    instance = cv2.imdecode(np.fromfile(str(instance_path), dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    assert semantic.shape == (64, 80)
    assert set(np.unique(semantic)) == {0, 1}
    assert set(np.unique(instance)) == {0, 1, 2}

    with (dest / "manifest.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0][0] == "berkas"
    assert rows[1][3] == "2"


def test_export_yolo_segmentation_has_polygon_columns(project, tmp_path):
    dest = tmp_path / "seg"
    export_project(project, ExportOptions(dest=dest, coco=False, yolo_det=False, yolo_seg=True, masks=False, manifest=False))
    labels = dest / "yolo_segmentasi" / "labels" / "all" / "gambar_1.txt"
    lines = [line for line in labels.read_text(encoding="utf-8").splitlines() if line]
    assert len(lines) == 2
    for line in lines:
        parts = line.split()
        assert len(parts) == 9
        assert len(parts[1:]) % 2 == 0


def test_export_skips_images_without_annotation(project, tmp_path):
    dest = tmp_path / "tanpa"
    report = export_project(project, ExportOptions(dest=dest))
    assert report.images == 1
    assert (dest / "coco" / "annotations.json").is_file()


def test_split_writes_assignment_files(project, tmp_path):
    dest = tmp_path / "bagi"
    report = export_project(project, ExportOptions(dest=dest, split="80:10:10"))
    assert report.split_counts == {"train": 1}
    assert (dest / "pembagian" / "train.txt").is_file()


def test_unknown_label_becomes_extra_category(project, tmp_path):
    annotation = project.load_annotation(project.image_paths[0])
    annotation.shapes.append(Shape("darah", "polygon", [[5, 5], [15, 5], [15, 15]]))
    project.save_annotation(project.image_paths[0], annotation)

    dest = tmp_path / "label"
    report = export_project(project, ExportOptions(dest=dest))
    coco = json.loads((dest / "coco" / "annotations.json").read_text(encoding="utf-8"))
    names = [item["name"] for item in coco["categories"]]
    assert names == ["polyp", "darah"]
    assert report.per_class["darah"] == 1


def test_no_annotations_reports_note(project, tmp_path):
    empty = Annotation(image_name="x", width=10, height=10)
    for path in project.image_paths:
        project.save_annotation(path, empty)
    report = export_project(project, ExportOptions(dest=tmp_path / "kosong"))
    assert report.images == 3
    assert report.shapes == 0

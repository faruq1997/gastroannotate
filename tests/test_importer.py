from pathlib import Path

import numpy as np

from gastroannotate.core.importer import MaskImportOptions, import_masks, mask_to_shapes


def _write_mask(path: Path, circle: bool = True) -> None:
    import cv2

    mask = np.zeros((64, 80), dtype=np.uint8)
    if circle:
        cv2.circle(mask, (40, 32), 18, 255, thickness=-1)
    else:
        cv2.rectangle(mask, (10, 10), (60, 40), 255, thickness=-1)
    ok, buffer = cv2.imencode(".png", mask)
    assert ok
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buffer.tobytes())


def test_mask_to_shapes_finds_one_contour():
    mask = np.zeros((64, 80), dtype=np.uint8)
    import cv2

    cv2.circle(mask, (40, 32), 18, 255, thickness=-1)
    shapes = mask_to_shapes(mask, "polyp", min_area=10, epsilon=1.5)
    assert len(shapes) == 1
    assert shapes[0].kind == "polygon"
    assert len(shapes[0].points) >= 3
    assert shapes[0].area() > 500


def test_small_contours_are_ignored():
    mask = np.zeros((20, 20), dtype=np.uint8)
    mask[1:3, 1:3] = 255
    assert mask_to_shapes(mask, "polyp", min_area=50) == []


def test_import_masks_writes_annotations(project, tmp_path):
    masks = tmp_path / "mask"
    _write_mask(masks / "gambar_2.png")
    _write_mask(masks / "gambar_10.png", circle=False)

    options = MaskImportOptions(source=masks, class_name="polyp")
    report = import_masks(project, options)

    assert report.matched == 2
    assert report.shapes == 2
    assert report.missing == 1

    annotation = project.load_annotation(project.image_paths[1])
    assert len(annotation.shapes) == 1
    assert annotation.shapes[0].label == "polyp"
    assert annotation.width == 80


def test_import_masks_can_replace(project, tmp_path):
    masks = tmp_path / "mask2"
    _write_mask(masks / "gambar_1.png")

    options = MaskImportOptions(source=masks, class_name="polyp", replace=True)
    import_masks(project, options)

    annotation = project.load_annotation(project.image_paths[0])
    assert len(annotation.shapes) == 1


def test_mask_with_other_size_is_skipped(project, tmp_path):
    import numpy as np
    import cv2

    masks = tmp_path / "kecil"
    masks.mkdir()
    mask = np.zeros((32, 40), dtype=np.uint8)
    cv2.circle(mask, (20, 16), 8, 255, thickness=-1)
    ok, buffer = cv2.imencode(".png", mask)
    assert ok
    (masks / "gambar_2.png").write_bytes(buffer.tobytes())

    report = import_masks(
        project,
        MaskImportOptions(source=masks, class_name="polyp"),
        size_resolver=lambda _path: (80, 64),
    )
    assert report.matched == 0
    assert report.shapes == 0
    assert any("tidak sama" in note for note in report.notes)
    assert not project.annotation_path(project.image_paths[1]).is_file()

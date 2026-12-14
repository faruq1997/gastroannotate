import json

import pytest

from gastroannotate.core.annotation import (
    Annotation,
    AnnotationError,
    Shape,
    load_annotation,
    save_annotation,
)


def test_missing_file_returns_empty_annotation(tmp_path):
    annotation = load_annotation(tmp_path / "tidak-ada.json", width=20, height=10)
    assert annotation.shapes == []
    assert annotation.width == 20
    assert annotation.height == 10


def test_unknown_keys_are_preserved(tmp_path):
    path = tmp_path / "a.json"
    path.write_text(
        json.dumps(
            {
                "version": "5.2.1",
                "flags": {},
                "shapes": [
                    {
                        "label": "polyp",
                        "points": [[1, 2], [5, 2], [5, 6]],
                        "shape_type": "polygon",
                        "group_id": None,
                    }
                ],
                "imagePath": "a.png",
                "imageData": None,
                "imageHeight": 40,
                "imageWidth": 60,
                "catatan_pribadi": {"sumber": "kvasir"},
            }
        ),
        encoding="utf-8",
    )
    annotation = load_annotation(path)
    assert len(annotation.shapes) == 1
    assert annotation.shapes[0].kind == "polygon"
    assert annotation.extra["catatan_pribadi"] == {"sumber": "kvasir"}

    save_annotation(path, annotation)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["catatan_pribadi"] == {"sumber": "kvasir"}
    assert raw["gastroannotate"]["app"] == "GastroAnnotate"
    assert raw["shapes"][0]["shape_type"] == "polygon"


def test_rect_is_normalized_on_save(tmp_path):
    path = tmp_path / "b.json"
    annotation = Annotation(
        image_name="b.png",
        width=100,
        height=100,
        shapes=[Shape("polyp", "rect", [[80, 70], [20, 30]])],
    )
    save_annotation(path, annotation)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["shapes"][0]["points"] == [[80.0, 70.0], [20.0, 30.0]]
    assert raw["shapes"][0]["shape_type"] == "rectangle"


def test_invalid_shapes_are_skipped(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(
        json.dumps(
            {
                "shapes": [
                    {"label": "polyp", "points": [[1, 1]], "shape_type": "polygon"},
                    {"label": "", "points": [[1, 1], [2, 2]], "shape_type": "polygon"},
                    {"points": [[1, 1], [2, 2], [3, 1]], "shape_type": "polygon"},
                    {"label": "polyp", "points": [[0, 0], [4, 0], [4, 4]], "shape_type": "polygon"},
                ]
            }
        ),
        encoding="utf-8",
    )
    annotation = load_annotation(path)
    assert len(annotation.shapes) == 1


def test_broken_json_raises(tmp_path):
    path = tmp_path / "d.json"
    path.write_text("{ bukan json", encoding="utf-8")
    with pytest.raises(AnnotationError):
        load_annotation(path)


def test_area_and_bounds():
    polygon = Shape("polyp", "polygon", [[0, 0], [10, 0], [10, 10], [0, 10]])
    assert polygon.area() == pytest.approx(100.0)
    assert polygon.bbox_xywh() == (0, 0, 10, 10)

    rect = Shape("polyp", "rect", [[30, 40], [10, 20]])
    assert rect.area() == pytest.approx(400.0)
    rect.normalize()
    assert rect.points == [[10, 20], [30, 40]]

"""Pengujian modul AI: pembacaan balasan Roboflow, pemetaan kelas, dan alur UI.

Tidak ada permintaan jaringan di sini. Semua balasan dibuat sebagai data uji,
karena tes yang memanggil layanan sungguhan akan gagal saat offline dan memakai
kuota akun.
"""

from __future__ import annotations

import io
import json

import pytest

from gastroannotate.core.ai import (
    AiError,
    AiSettings,
    infer_image,
    match_class,
    parse_predictions,
)
from gastroannotate.core.annotation import KIND_POLYGON, KIND_RECT


def _polygon_payload() -> dict:
    return {
        "predictions": [
            {
                "class": "polyp",
                "confidence": 0.91,
                "points": [
                    {"x": 10.0, "y": 12.0},
                    {"x": 40.0, "y": 12.0},
                    {"x": 40.0, "y": 44.0},
                    {"x": 10.0, "y": 44.0},
                ],
            }
        ],
        "image": {"width": 80, "height": 64},
    }


def _box_payload() -> dict:
    return {
        "predictions": [
            {"class": "polyp", "confidence": 0.7, "x": 40.0, "y": 32.0, "width": 20.0, "height": 10.0}
        ]
    }


def test_polygon_points_become_polygon_shape():
    result = parse_predictions(_polygon_payload(), 80, 64)
    assert result.raw_count == 1
    assert len(result.predictions) == 1
    prediction = result.predictions[0]
    assert prediction.kind == KIND_POLYGON
    assert prediction.label == "polyp"
    assert prediction.points[0] == [10.0, 12.0]
    assert prediction.confidence == pytest.approx(0.91)


def test_box_only_payload_becomes_rectangle():
    result = parse_predictions(_box_payload(), 80, 64)
    assert len(result.predictions) == 1
    prediction = result.predictions[0]
    assert prediction.kind == KIND_RECT
    # x dan y dari Roboflow adalah titik tengah, bukan sudut kiri atas.
    assert prediction.points == [[30.0, 27.0], [50.0, 37.0]]


def test_points_win_over_box_when_both_present():
    payload = {
        "predictions": [
            {
                "class": "polyp",
                "confidence": 0.5,
                "x": 40.0,
                "y": 32.0,
                "width": 20.0,
                "height": 10.0,
                "points": [{"x": 1, "y": 1}, {"x": 9, "y": 1}, {"x": 9, "y": 9}],
            }
        ]
    }
    result = parse_predictions(payload, 80, 64)
    assert result.predictions[0].kind == KIND_POLYGON


def test_objects_outside_image_are_clamped():
    payload = {
        "predictions": [
            {
                "class": "polyp",
                "confidence": 0.6,
                "points": [{"x": -20, "y": -20}, {"x": 200, "y": -20}, {"x": 200, "y": 200}],
            }
        ]
    }
    result = parse_predictions(payload, 80, 64)
    points = result.predictions[0].points
    assert all(0.0 <= x <= 80.0 and 0.0 <= y <= 64.0 for x, y in points)


def test_degenerate_and_incomplete_entries_are_skipped():
    payload = {
        "predictions": [
            {"class": "polyp", "confidence": 0.5, "points": [{"x": 1, "y": 1}, {"x": 2, "y": 2}]},
            {"confidence": 0.4, "x": 1, "y": 1, "width": 4, "height": 4},
            {"class": "polyp", "confidence": 0.9, "points": [{"x": 5, "y": 5}, {"x": 25, "y": 5}, {"x": 25, "y": 25}]},
            "bukan objek",
        ]
    }
    result = parse_predictions(payload, 80, 64)
    assert result.raw_count == 4
    assert len(result.predictions) == 1
    assert result.skipped == 3


def test_predictions_sorted_by_confidence():
    payload = {
        "predictions": [
            {"class": "polyp", "confidence": 0.3, "points": [{"x": 1, "y": 1}, {"x": 9, "y": 1}, {"x": 9, "y": 9}]},
            {"class": "polyp", "confidence": 0.8, "points": [{"x": 2, "y": 2}, {"x": 12, "y": 2}, {"x": 12, "y": 12}]},
        ]
    }
    result = parse_predictions(payload, 80, 64)
    assert [p.confidence for p in result.predictions] == [0.8, 0.3]


def test_missing_predictions_key_is_reported():
    result = parse_predictions({"error": "kuota habis"}, 80, 64)
    assert result.predictions == []
    assert result.notes


def test_class_matching_is_case_insensitive_and_falls_back():
    assert match_class("Polyp", ["polyp"]) == "polyp"
    assert match_class("polyp", ["lumen"]) == "polyp"
    assert match_class("polip", ["polyp"]) == "polip"


def test_numeric_class_id_maps_to_project_class():
    """Model Roboflow satu kelas mengirim class "0", bukan nama kelasnya."""
    assert match_class("0", ["polyp"]) == "polyp"
    assert match_class("0", ["polyp", "lumen"]) == "polyp"
    assert match_class("1", ["polyp", "lumen"]) == "lumen"
    assert match_class("9", ["polyp"]) == "9"
    assert match_class("0", []) == "0"


def test_unconfigured_settings_raise_clear_error(tmp_path):
    image = tmp_path / "gambar.png"
    image.write_bytes(b"bukan gambar")
    with pytest.raises(AiError, match="API key"):
        infer_image(image, AiSettings(api_key="", model_id="kvasir-seg-d0wwf/1"))


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc) -> bool:
        return False


def test_infer_sends_api_key_header_and_reads_polygon(tmp_path, qapp):
    from tests.conftest import write_png

    image = tmp_path / "gambar.png"
    write_png(image, height=64, width=80)
    captured: dict = {}

    def fake_open(request, timeout=0):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = request.data
        return _FakeResponse(json.dumps(_polygon_payload()).encode("utf-8"))

    settings = AiSettings(api_key="kunci-uji", model_id="kvasir-seg-d0wwf/1", confidence=0.5)
    result = infer_image(image, settings, opener=fake_open)

    assert captured["url"] == "https://serverless.roboflow.com/kvasir-seg-d0wwf/1"
    assert captured["headers"]["Api-key"] == "kunci-uji"
    assert b'name="confidence"' in captured["body"]
    assert b'name="file"' in captured["body"]
    assert len(result.predictions) == 1
    assert result.image_width == 80
    assert result.image_height == 64


def test_http_error_is_translated_to_readable_message(tmp_path, qapp):
    import urllib.error

    from tests.conftest import write_png

    image = tmp_path / "gambar.png"
    write_png(image, height=32, width=32)

    def fake_open(request, timeout=0):
        raise urllib.error.HTTPError(
            request.full_url,
            403,
            "Forbidden",
            {},
            io.BytesIO(json.dumps({"message": "Kuota habis"}).encode("utf-8")),
        )

    with pytest.raises(AiError, match="Kuota habis"):
        infer_image(image, AiSettings(api_key="kunci"), opener=fake_open)


def test_api_key_falls_back_to_query_after_401(tmp_path, qapp):
    """Sebagian server Roboflow menolak header API-Key dan hanya menerima query."""
    import urllib.error

    from tests.conftest import write_png

    image = tmp_path / "gambar.png"
    write_png(image, height=64, width=80)
    seen: list[str] = []

    def fake_open(request, timeout=0):
        seen.append(request.full_url)
        if "api_key=" not in request.full_url:
            raise urllib.error.HTTPError(
                request.full_url,
                401,
                "Unauthorized",
                {},
                io.BytesIO(json.dumps({"message": "Unauthorized api_key"}).encode("utf-8")),
            )
        return _FakeResponse(json.dumps(_polygon_payload()).encode("utf-8"))

    result = infer_image(image, AiSettings(api_key="kunci-uji"), opener=fake_open)
    assert len(seen) == 2
    assert "api_key=kunci-uji" in seen[1]
    assert len(result.predictions) == 1


def test_401_on_both_attempts_reports_last_error(tmp_path, qapp):
    import urllib.error

    from tests.conftest import write_png

    image = tmp_path / "gambar.png"
    write_png(image, height=32, width=32)
    calls: list[str] = []

    def fake_open(request, timeout=0):
        calls.append(request.full_url)
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            {},
            io.BytesIO(json.dumps({"message": "Unauthorized api_key"}).encode("utf-8")),
        )

    with pytest.raises(AiError, match="401"):
        infer_image(image, AiSettings(api_key="kunci-salah"), opener=fake_open)
    assert len(calls) == 2


def test_missing_image_file_raises(tmp_path):
    with pytest.raises(AiError, match="tidak ditemukan"):
        infer_image(tmp_path / "tidak-ada.png", AiSettings(api_key="kunci"))


# --------------------------------------------------------------------- UI


def _fake_infer(monkeypatch, payload):
    from gastroannotate.core.ai import AiResult, parse_predictions
    import gastroannotate.ui.mainwindow as module

    def fake(image_path, settings, opener=None):
        return parse_predictions(payload, 80, 64)

    monkeypatch.setattr(module, "infer_image", fake)
    return AiResult


def test_ai_detect_appends_shapes_and_is_undoable(qapp, project, monkeypatch):
    from gastroannotate.ui.mainwindow import MainWindow

    _fake_infer(monkeypatch, _polygon_payload())
    window = MainWindow()
    window.load_project(project)
    window._ai = AiSettings(api_key="kunci-uji")
    before = len(window._annotation.shapes)

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "gastroannotate.ui.mainwindow.InfoDialog.exec", lambda self: shown.append((self.windowTitle(), ""))
    )
    window.detect_with_ai()

    assert len(window._annotation.shapes) == before + 1
    assert window._annotation.shapes[-1].label == "polyp"
    assert window._annotation.shapes[-1].kind == KIND_POLYGON
    assert shown and shown[0][0] == "Deteksi AI selesai"

    window.undo()
    assert len(window._annotation.shapes) == before
    window.close()


def test_ai_detect_without_key_opens_settings_and_stops(qapp, project, monkeypatch):
    from gastroannotate.ui.mainwindow import MainWindow

    window = MainWindow()
    window.load_project(project)
    window._ai = AiSettings(api_key="")
    before = len(window._annotation.shapes)

    opened: list[str] = []
    monkeypatch.setattr(
        "gastroannotate.ui.mainwindow.AiSettingsDialog.exec",
        lambda self: opened.append(self.windowTitle()) or 0,
    )
    window.detect_with_ai()

    assert opened == ["Pengaturan AI Deteksi"]
    assert len(window._annotation.shapes) == before
    window.close()


def test_ai_detect_reports_empty_result(qapp, project, monkeypatch):
    from gastroannotate.ui.mainwindow import MainWindow

    _fake_infer(monkeypatch, {"predictions": []})
    window = MainWindow()
    window.load_project(project)
    window._ai = AiSettings(api_key="kunci-uji")
    before = len(window._annotation.shapes)

    warned: list[str] = []
    monkeypatch.setattr(
        "gastroannotate.ui.mainwindow.MainWindow._warn",
        lambda self, title, text: warned.append(title),
    )
    window.detect_with_ai()

    assert warned == ["Tidak ada objek terdeteksi"]
    assert len(window._annotation.shapes) == before
    window.close()


def test_ai_detect_reports_error_without_crashing(qapp, project, monkeypatch):
    import gastroannotate.ui.mainwindow as module
    from gastroannotate.ui.mainwindow import MainWindow

    def boom(image_path, settings, opener=None):
        raise AiError("Tidak bisa menghubungi layanan inferensi.")

    monkeypatch.setattr(module, "infer_image", boom)
    window = MainWindow()
    window.load_project(project)
    window._ai = AiSettings(api_key="kunci-uji")

    errors: list[str] = []
    monkeypatch.setattr(
        "gastroannotate.ui.mainwindow.MainWindow._error",
        lambda self, title, text: errors.append(title),
    )
    window.detect_with_ai()

    assert errors == ["Deteksi AI gagal"]
    window.close()


def test_ai_settings_round_trip_through_qsettings(qapp, project):
    from gastroannotate.ui.mainwindow import MainWindow

    window = MainWindow()
    window._ai = AiSettings(
        api_key="kunci-tersimpan", model_id="kvasir-seg-d0wwf/1", confidence=0.55, overlap=0.2
    )
    window._save_ai_settings()
    window.close()

    again = MainWindow()
    assert again._ai.api_key == "kunci-tersimpan"
    assert again._ai.confidence == pytest.approx(0.55)
    assert again._ai.overlap == pytest.approx(0.2)
    assert again._ai.configured
    again.close()


def test_api_key_is_never_written_into_project_folder(qapp, project):
    from gastroannotate.ui.mainwindow import MainWindow

    window = MainWindow()
    window._ai = AiSettings(api_key="kunci-rahasia-uji")
    window._save_ai_settings()
    window.close()

    for path in project.root.rglob("*"):
        if path.is_file():
            assert b"kunci-rahasia-uji" not in path.read_bytes(), f"kunci bocor ke {path}"

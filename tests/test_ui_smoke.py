from PySide6.QtCore import QPointF

from gastroannotate.core.annotation import KIND_POLYGON, KIND_RECT
from gastroannotate.ui.mainwindow import MainWindow


def test_window_opens_project_and_edits(qapp, project):
    window = MainWindow()
    window.load_project(project)

    assert window._current_index == 0
    assert window._annotation is not None
    assert len(window._annotation.shapes) == 2

    window._apply_theme("terang")
    window._apply_theme("gelap")

    window._set_tool("kotak")
    canvas = window._canvas
    assert canvas.has_image

    canvas.begin_draft(KIND_RECT, QPointF(5, 5))
    canvas.update_draft_cursor(QPointF(30, 25))
    created = canvas.finish_draft()
    assert created is not None
    assert len(window._annotation.shapes) == 3

    window.undo()
    assert len(window._annotation.shapes) == 2
    window.redo()
    assert len(window._annotation.shapes) == 3

    assert window.save_current(force=True)
    assert project.annotation_path(project.image_paths[0]).is_file()


def test_polygon_tool_needs_three_points(qapp, project):
    window = MainWindow()
    window.load_project(project)
    window._set_tool("poligon")
    canvas = window._canvas

    canvas.begin_draft(KIND_POLYGON, QPointF(10, 10))
    canvas.add_draft_point(QPointF(40, 10))
    canvas.add_draft_point(QPointF(40, 30))
    created = canvas.finish_draft()

    assert created is not None
    assert created.kind == KIND_POLYGON
    assert len(window._annotation.shapes) == 3


def test_polygon_with_two_points_is_discarded(qapp, project):
    window = MainWindow()
    window.load_project(project)
    canvas = window._canvas
    canvas.begin_draft(KIND_POLYGON, QPointF(10, 10))
    canvas.add_draft_point(QPointF(40, 10))
    assert canvas.finish_draft() is None
    assert len(window._annotation.shapes) == 2


def test_navigation_saves_previous_image(qapp, project):
    window = MainWindow()
    window.load_project(project)
    window._set_tool("kotak")
    window._canvas.begin_draft(KIND_RECT, QPointF(5, 5))
    window._canvas.update_draft_cursor(QPointF(25, 25))
    window._canvas.finish_draft()

    window.open_index(1)
    assert window._current_index == 1
    assert window._annotation is not None
    assert project.annotation_path(project.image_paths[0]).is_file()


def test_next_and_previous_clamp_at_edges(qapp, project):
    window = MainWindow()
    window.load_project(project)
    window.step_image(-1)
    assert window._current_index == 0
    window.step_image(1)
    assert window._current_index == 1


def test_class_hotkey_switches_active_class(qapp, project):
    window = MainWindow()
    window.load_project(project)
    window._project.classes.append(type(window._project.classes[0])("darah", "#8C3B3B", True))
    window._refresh_classes()
    window._activate_class_at(1)
    assert window._active_class == "darah"


def test_empty_dataset_shows_message(qapp, tmp_path):
    from gastroannotate.core.project import Project

    folder = tmp_path / "kosong"
    folder.mkdir()
    project = Project.create(folder, "Kosong")
    window = MainWindow()
    window.load_project(project)
    assert window._project is not None
    assert window._annotation is None
    assert window._canvas_stack.currentWidget() is window._message_page


def test_help_and_about_dialogs_are_reachable(qapp, project):
    window = MainWindow()
    window.load_project(project)
    assert window.act_help.shortcut().toString()
    assert window.act_about.text().startswith("Tentang")
    window.close()


def test_manual_action_points_to_shipped_html(qapp, project, monkeypatch):
    from pathlib import Path

    opened: list[str] = []
    monkeypatch.setattr(
        "gastroannotate.ui.mainwindow.QDesktopServices.openUrl",
        lambda url: opened.append(url.toLocalFile()) or True,
    )
    window = MainWindow()
    window.load_project(project)
    assert window.act_manual.shortcut().toString() == "F1"
    assert Path("docs/manual.html").is_file()
    window.open_manual()
    assert len(opened) == 1
    assert opened[0].endswith("docs/manual.html")
    window.close()


def test_missing_manual_warns_instead_of_opening_browser(qapp, project, monkeypatch, tmp_path):
    opened: list[str] = []
    warned: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "gastroannotate.ui.mainwindow.QDesktopServices.openUrl",
        lambda url: opened.append(url.toString()) or True,
    )
    window = MainWindow()
    window.load_project(project)
    monkeypatch.setattr(window, "_manual_candidates", lambda: [tmp_path / "docs" / "manual.html"])
    monkeypatch.setattr(window, "_warn", lambda title, text: warned.append((title, text)))
    window.open_manual()
    assert opened == []
    assert warned and "tidak ditemukan" in warned[0][0]
    window.close()


def test_dialogs_can_be_constructed(qapp):
    from gastroannotate.ui.dialogs import ClassDialog, InfoDialog

    dialog = InfoDialog("Judul", "Kepala", "Isi")
    assert dialog.windowTitle() == "Judul"
    dialog.close()

    class_dialog = ClassDialog()
    class_dialog._name.setText("polyp")
    assert class_dialog.result_class().name == "polyp"
    class_dialog.close()


def test_broken_annotation_is_backed_up_before_save(qapp, project):
    target = project.image_paths[1]
    broken = project.annotation_path(target)
    broken.write_text("{ bukan json", encoding="utf-8")

    window = MainWindow()
    window.load_project(project)
    note = window._backup_broken_annotation(target)
    assert "rusak" in note
    assert broken.with_suffix(".rusak.json").is_file()
    window.close()


def test_welcome_offers_last_project(qapp, project):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QPushButton

    from gastroannotate.brand import APP_NAME, ORG_NAME

    settings = QSettings(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, ORG_NAME, APP_NAME
    )
    settings.setValue("proyek_terakhir", str(project.root))
    window = MainWindow()
    labels = [button.text() for button in window.findChildren(QPushButton)]
    assert any(text.startswith("Lanjutkan:") for text in labels)
    window.close()

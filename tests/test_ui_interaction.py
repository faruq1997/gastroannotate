from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from gastroannotate.core.project import AnnotationClass
from gastroannotate.ui.dialogs import ClassDialog
from gastroannotate.ui.mainwindow import MainWindow


def _siapkan(qapp, project, tambah_kelas: bool = False) -> MainWindow:
    if tambah_kelas and "instrumen" not in project.class_names():
        project.classes.append(AnnotationClass("instrumen", "#3F7EA6", True))
        project.save()
    window = MainWindow()
    window.show()
    window.load_project(project)
    QApplication.processEvents()
    return window


def test_tarik_mouse_membuat_kotak(qapp, project):
    window = _siapkan(qapp, project)
    window._tool_actions["kotak"].trigger()

    canvas = window._canvas
    viewport = canvas.viewport()
    mulai = canvas.mapFromScene(QPointF(6, 6))
    akhir = canvas.mapFromScene(QPointF(40, 30))

    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, mulai)
    QTest.mouseMove(viewport, akhir, 10)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, akhir)
    QApplication.processEvents()

    assert len(window._annotation.shapes) == 3
    assert window._annotation.shapes[-1].kind == "rect"
    window.close()


def test_aksi_hapus_dan_urungkan(qapp, project):
    window = _siapkan(qapp, project)
    window._tool_actions["kotak"].trigger()
    canvas = window._canvas
    viewport = canvas.viewport()
    QTest.mousePress(
        viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        canvas.mapFromScene(QPointF(5, 5)),
    )
    QTest.mouseMove(viewport, canvas.mapFromScene(QPointF(35, 25)), 10)
    QTest.mouseRelease(
        viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        canvas.mapFromScene(QPointF(35, 25)),
    )
    QApplication.processEvents()
    assert len(window._annotation.shapes) == 3

    window.act_delete.trigger()
    assert len(window._annotation.shapes) == 2
    window.act_undo.trigger()
    assert len(window._annotation.shapes) == 3
    window.close()


def test_klik_baris_kelas_mengubah_kelas_aktif(qapp, project):
    window = _siapkan(qapp, project, tambah_kelas=True)
    assert window._active_class == "polyp"
    window.class_panel._list.setCurrentRow(1)
    assert window._active_class == "instrumen"
    window.close()


def test_escape_menutup_dialog(qapp):
    dialog = ClassDialog()
    dialog.show()
    QApplication.processEvents()
    assert dialog.isVisible()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    QApplication.processEvents()
    assert not dialog.isVisible()


def test_empty_project_shows_placeholder(qapp, tmp_path):
    from gastroannotate.core.project import Project

    window = MainWindow()
    window.load_project(Project.create(tmp_path))
    assert window.image_panel._stacked.currentWidget() is window.image_panel._empty
    assert window.shape_panel._stacked.currentWidget() is window.shape_panel._empty
    assert "belum berisi gambar" in window._message_label.text()
    window.close()


def test_ganti_tema_lewat_menu(qapp, project):
    window = _siapkan(qapp, project)
    window.act_theme_light.trigger()
    assert window._palette_key == "terang"
    window.act_theme_dark.trigger()
    assert window._palette_key == "gelap"
    window.close()


def test_toolbar_tools_and_zoom(qapp, project):
    window = _siapkan(qapp, project)
    for name in ("kotak", "poligon", "selekt"):
        window._tool_actions[name].trigger()
        assert window._canvas.tool.name == name

    before = window._canvas.zoom
    window.act_zoom_in.trigger()
    assert window._canvas.zoom > before
    window.act_actual.trigger()
    assert abs(window._canvas.zoom - 1.0) < 1e-6
    window.act_fit.trigger()
    assert window._canvas.zoom > 0

    assert not window.act_prev.isEnabled()
    window.act_next.trigger()
    assert window._current_index == 1
    window.close()


def test_shape_panel_selection_deletes_shape(qapp, project):
    window = _siapkan(qapp, project)
    window.shape_panel._list.setCurrentRow(0)
    QApplication.processEvents()
    assert window._canvas.selected_indices() == [0]

    window.shape_panel._delete.click()
    QApplication.processEvents()
    assert len(window._annotation.shapes) == 1
    window.close()


def test_clicking_image_row_opens_it(qapp, project):
    window = _siapkan(qapp, project)
    image_list = window.image_panel._list
    rect = image_list.visualItemRect(image_list.item(2))
    QTest.mouseClick(
        image_list.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        rect.center(),
    )
    QApplication.processEvents()
    assert window._current_index == 2
    window.close()


def test_export_dialog_requires_a_format(qapp, project):
    from gastroannotate.ui.dialogs import ExportDialog

    dialog = ExportDialog(project)
    for box in (dialog._coco, dialog._yolo_det, dialog._yolo_seg, dialog._masks, dialog._manifest):
        box.setChecked(False)
    dialog._accept()
    assert dialog.result() == 0
    assert dialog._error.isVisibleTo(dialog)
    dialog.close()


def test_new_project_dialog_rejects_missing_folder(qapp, tmp_path):
    from gastroannotate.ui.dialogs import NewProjectDialog

    dialog = NewProjectDialog()
    dialog._folder.setText(str(tmp_path / "tidak-ada"))
    dialog._accept()
    assert dialog.result() == 0
    assert dialog._error.isVisibleTo(dialog)
    dialog.close()


def test_mask_import_dialog_rejects_missing_folder(qapp, project):
    from gastroannotate.ui.dialogs import MaskImportDialog

    dialog = MaskImportDialog(project)
    dialog._accept()
    assert dialog.result() == 0
    assert dialog._error.isVisibleTo(dialog)
    dialog.close()


def test_welcome_open_button_handles_cancel(qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QPushButton

    monkeypatch.setattr(
        QFileDialog, "getExistingDirectory", staticmethod(lambda *args, **kwargs: "")
    )
    window = MainWindow()
    button = next(
        item for item in window.findChildren(QPushButton) if item.text() == "Buka proyek"
    )
    button.click()
    QApplication.processEvents()
    assert window._project is None
    window.close()

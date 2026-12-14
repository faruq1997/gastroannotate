"""Jendela utama GastroAnnotate."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QImage,
    QImageReader,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ..brand import (
    APP_NAME,
    APP_TAGLINE,
    APP_VERSION,
    ORG_NAME,
    PROJECT_FAMILY,
    WINDOW_TITLE,
)
from ..core.ai import AiError, AiSettings, infer_image, match_class
from ..core.annotation import Annotation, AnnotationError, Shape
from ..core.exporter import ExportCancelled, export_project
from ..core.history import History
from ..core.importer import ImportCancelled, import_masks as import_mask_files
from ..core.project import Project, ProjectError
from .canvas import CanvasView
from .dialogs import (
    AiSettingsDialog,
    ClassDialog,
    ExportDialog,
    InfoDialog,
    MaskImportDialog,
    NewProjectDialog,
)
from .panels import ClassPanel, ImagePanel, ShapePanel
from .theme import DEFAULT_KEY, GELAP, PALETTES, TERANG, stylesheet
from .tools import create_tool

AUTOSAVE_MS = 700


class MainWindow(QMainWindow):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = QSettings(
            QSettings.Format.IniFormat,
            QSettings.Scope.UserScope,
            ORG_NAME,
            APP_NAME,
        )
        key = str(self._settings.value("tema", DEFAULT_KEY))
        self._palette_key = key if key in PALETTES else DEFAULT_KEY
        self._palette = PALETTES[self._palette_key]
        self._ai = self._load_ai_settings()

        self._project: Project | None = None
        self._annotation: Annotation | None = None
        self._current_index = -1
        self._history = History()
        self._active_class = ""
        self._tool_name = "selekt"
        self._dirty = False
        self._syncing = False
        self._image_size = (0, 0)

        self._autosave = QTimer(self)
        self._autosave.setSingleShot(True)
        self._autosave.setInterval(AUTOSAVE_MS)
        self._autosave.timeout.connect(self.save_current)

        self.setWindowTitle(WINDOW_TITLE)
        self.setMinimumSize(1040, 640)
        self.resize(1440, 900)

        self._build_ui()
        self._build_actions()
        self._apply_theme(self._palette_key, announce=False)
        self._set_tool("selekt")
        self._update_actions()
        self._restore_geometry()

    # ------------------------------------------------------------------- UI

    def _build_ui(self) -> None:
        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_welcome())
        self._stack.addWidget(self._build_workspace())
        self.setCentralWidget(self._stack)
        self._build_statusbar()

    def _build_welcome(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(48, 48, 48, 48)
        outer.addStretch(1)

        card = QFrame()
        card.setObjectName("panel")
        card.setFixedWidth(600)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(30, 28, 30, 28)
        inner.setSpacing(14)

        title = QLabel(APP_NAME)
        title.setProperty("role", "headline")
        tagline = QLabel(APP_TAGLINE)
        tagline.setProperty("role", "muted")
        family = QLabel(PROJECT_FAMILY)
        family.setProperty("role", "muted")

        body = QLabel(
            "Buka folder proyek yang sudah berisi project.json, atau buat proyek baru "
            "di folder yang berisi gambar endoskopi. Anotasi disimpan otomatis sebagai "
            "JSON per gambar dan bisa diekspor ke COCO, YOLO, maupun mask PNG."
        )
        body.setWordWrap(True)

        buttons = QHBoxLayout()
        open_button = QPushButton("Buka proyek")
        open_button.setProperty("role", "primary")
        open_button.clicked.connect(self.open_project_dialog)
        new_button = QPushButton("Proyek baru")
        new_button.setProperty("role", "quiet")
        new_button.clicked.connect(self.new_project_dialog)
        buttons.addWidget(open_button)
        buttons.addWidget(new_button)

        last_folder = self._last_project_folder()
        if last_folder is not None:
            last_button = QPushButton(f"Lanjutkan: {last_folder.name}")
            last_button.setProperty("role", "quiet")
            last_button.setToolTip(str(last_folder))
            last_button.clicked.connect(lambda: self.open_project_path(last_folder))
            buttons.addWidget(last_button)
        buttons.addStretch(1)

        inner.addWidget(title)
        inner.addWidget(tagline)
        inner.addWidget(family)
        inner.addSpacing(6)
        inner.addWidget(body)
        inner.addSpacing(8)
        inner.addLayout(buttons)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card, 0)
        row.addStretch(1)
        outer.addLayout(row, 0)
        outer.addStretch(1)
        return page

    def _build_workspace(self) -> QWidget:
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.image_panel = ImagePanel()
        self.image_panel.image_selected.connect(self.open_index)

        self._canvas = CanvasView(self._palette)
        self._canvas.shape_created.connect(self._on_shape_created)
        self._canvas.selection_changed.connect(self._on_canvas_selection)
        self._canvas.zoom_changed.connect(self._on_zoom_changed)
        self._canvas.cursor_moved.connect(self._on_cursor_moved)
        self._canvas.edit_started.connect(self._on_edit_started)
        self._canvas.edit_finished.connect(self._on_edit_finished)

        self._message_label = QLabel("Belum ada proyek yang dibuka.")
        self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message_label.setWordWrap(True)
        self._message_label.setProperty("role", "muted")
        self._message_page = QWidget()
        message_layout = QVBoxLayout(self._message_page)
        message_layout.setContentsMargins(48, 48, 48, 48)
        message_layout.addWidget(self._message_label)

        self._canvas_stack = QStackedWidget()
        self._canvas_stack.addWidget(self._canvas)
        self._canvas_stack.addWidget(self._message_page)
        self._canvas_stack.setCurrentWidget(self._canvas)

        right = QSplitter(Qt.Orientation.Vertical)
        self.class_panel = ClassPanel()
        self.class_panel.class_selected.connect(self._on_class_selected)
        self.class_panel.add_requested.connect(self.add_class)
        self.class_panel.edit_requested.connect(self.edit_class)
        self.class_panel.delete_requested.connect(self.delete_class)

        self.shape_panel = ShapePanel(self._palette)
        self.shape_panel.selection_changed.connect(self._on_panel_selection)
        self.shape_panel.delete_requested.connect(self.delete_selected)

        right.addWidget(self.class_panel)
        right.addWidget(self.shape_panel)
        right.setSizes([320, 420])
        right.setMinimumWidth(260)

        splitter.addWidget(self.image_panel)
        splitter.addWidget(self._canvas_stack)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([260, 880, 300])
        return splitter

    def _build_statusbar(self) -> None:
        bar = self.statusBar()
        self._hint_label = QLabel("")
        self._hint_label.setProperty("role", "muted")
        bar.addWidget(self._hint_label, 1)

        self._coord_label = QLabel("")
        self._count_label = QLabel("")
        self._zoom_label = QLabel("")
        self._save_label = QLabel("")
        for label in (self._coord_label, self._count_label, self._zoom_label, self._save_label):
            label.setMinimumWidth(70)
            bar.addPermanentWidget(label)
        self._save_label.setMinimumWidth(130)

    def _build_actions(self) -> None:
        menu_file = self.menuBar().addMenu("Berkas")
        menu_edit = self.menuBar().addMenu("Sunting")
        menu_tool = self.menuBar().addMenu("Alat")
        menu_view = self.menuBar().addMenu("Tampilan")
        menu_help = self.menuBar().addMenu("Bantuan")

        self.act_open = QAction("Buka proyek…", self)
        self.act_open.setShortcut(QKeySequence(QKeySequence.StandardKey.Open))
        self.act_open.triggered.connect(self.open_project_dialog)

        self.act_new = QAction("Proyek baru…", self)
        self.act_new.setShortcut(QKeySequence(QKeySequence.StandardKey.New))
        self.act_new.triggered.connect(self.new_project_dialog)

        self.act_save = QAction("Simpan anotasi", self)
        self.act_save.setShortcut(QKeySequence(QKeySequence.StandardKey.Save))
        self.act_save.triggered.connect(lambda: self.save_current(force=True))

        self.act_export = QAction("Ekspor dataset…", self)
        self.act_export.setShortcut(QKeySequence("Ctrl+E"))
        self.act_export.triggered.connect(self.export_dataset)

        self.act_import = QAction("Impor mask sebagai poligon…", self)
        self.act_import.setShortcut(QKeySequence("Ctrl+I"))
        self.act_import.triggered.connect(self.import_mask_folder)

        self.act_stats = QAction("Ringkasan proyek", self)
        self.act_stats.setShortcut(QKeySequence("Ctrl+R"))
        self.act_stats.triggered.connect(self.show_project_summary)

        self.act_quit = QAction("Keluar", self)
        self.act_quit.setShortcut(QKeySequence(QKeySequence.StandardKey.Quit))
        self.act_quit.triggered.connect(self.close)

        for action in (
            self.act_open,
            self.act_new,
            self.act_save,
            None,
            self.act_export,
            self.act_import,
            None,
            self.act_stats,
            None,
            self.act_quit,
        ):
            if action is None:
                menu_file.addSeparator()
            else:
                menu_file.addAction(action)

        self.act_undo = QAction("Urungkan", self)
        self.act_undo.setShortcut(QKeySequence(QKeySequence.StandardKey.Undo))
        self.act_undo.triggered.connect(self.undo)

        self.act_redo = QAction("Ulangi", self)
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Shift+Z"), QKeySequence("Ctrl+Y")])
        self.act_redo.triggered.connect(self.redo)

        self.act_delete = QAction("Hapus objek terpilih", self)
        self.act_delete.setShortcut(QKeySequence(QKeySequence.StandardKey.Delete))
        self.act_delete.triggered.connect(self.delete_selected)

        self.act_clear = QAction("Hapus semua objek", self)
        self.act_clear.setShortcut(QKeySequence("Ctrl+Shift+Delete"))
        self.act_clear.triggered.connect(self.clear_shapes)

        self.act_relabel = QAction("Ganti label objek terpilih…", self)
        self.act_relabel.triggered.connect(self.relabel_selected)

        menu_edit.addAction(self.act_undo)
        menu_edit.addAction(self.act_redo)
        menu_edit.addSeparator()
        menu_edit.addAction(self.act_delete)
        menu_edit.addAction(self.act_clear)
        menu_edit.addSeparator()
        menu_edit.addAction(self.act_relabel)

        self._tool_group = QActionGroup(self)
        self._tool_group.setExclusive(True)
        self._tool_actions: dict[str, QAction] = {}
        for name, label, shortcut in (
            ("selekt", "Pilih", "V"),
            ("kotak", "Kotak", "R"),
            ("poligon", "Poligon", "P"),
        ):
            action = QAction(label, self)
            action.setCheckable(True)
            action.setShortcut(QKeySequence(shortcut))
            action.setData(name)
            action.setToolTip(f"{label} ({shortcut})")
            action.triggered.connect(lambda _checked=False, tool=name: self._set_tool(tool))
            self._tool_group.addAction(action)
            self._tool_actions[name] = action
            menu_tool.addAction(action)

        menu_tool.addSeparator()
        self.act_ai_detect = QAction("Deteksi polip dengan AI", self)
        self.act_ai_detect.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self.act_ai_detect.triggered.connect(self.detect_with_ai)
        self.act_ai_settings = QAction("Pengaturan AI…", self)
        self.act_ai_settings.triggered.connect(self.show_ai_settings)
        menu_tool.addAction(self.act_ai_detect)
        menu_tool.addAction(self.act_ai_settings)

        self.act_prev = QAction("Gambar sebelumnya", self)
        self.act_prev.setShortcut(QKeySequence("A"))
        self.act_prev.triggered.connect(lambda: self.step_image(-1))
        self.act_next = QAction("Gambar berikutnya", self)
        self.act_next.setShortcut(QKeySequence("D"))
        self.act_next.triggered.connect(lambda: self.step_image(1))
        menu_tool.addAction(self.act_prev)
        menu_tool.addAction(self.act_next)

        self.act_zoom_in = QAction("Perbesar", self)
        self.act_zoom_in.setShortcut(QKeySequence(QKeySequence.StandardKey.ZoomIn))
        self.act_zoom_in.triggered.connect(lambda: self._canvas.zoom_in())
        self.act_zoom_out = QAction("Perkecil", self)
        self.act_zoom_out.setShortcut(QKeySequence(QKeySequence.StandardKey.ZoomOut))
        self.act_zoom_out.triggered.connect(lambda: self._canvas.zoom_out())
        self.act_actual = QAction("Ukuran asli", self)
        self.act_actual.setShortcut(QKeySequence("Ctrl+0"))
        self.act_actual.triggered.connect(lambda: self._canvas.actual_size())
        self.act_fit = QAction("Sesuaikan layar", self)
        self.act_fit.setShortcut(QKeySequence("F"))
        self.act_fit.triggered.connect(lambda: self._canvas.fit_to_window())
        for action in (self.act_zoom_in, self.act_zoom_out, self.act_actual, self.act_fit):
            menu_view.addAction(action)
        menu_view.addSeparator()

        self.act_theme_dark = QAction("Tema gelap", self)
        self.act_theme_dark.setCheckable(True)
        self.act_theme_dark.triggered.connect(lambda: self._apply_theme(GELAP.key))
        self.act_theme_light = QAction("Tema terang", self)
        self.act_theme_light.setCheckable(True)
        self.act_theme_light.triggered.connect(lambda: self._apply_theme(TERANG.key))
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        theme_group.addAction(self.act_theme_dark)
        theme_group.addAction(self.act_theme_light)
        menu_view.addAction(self.act_theme_dark)
        menu_view.addAction(self.act_theme_light)

        self.act_help = QAction("Panduan singkat", self)
        self.act_help.setShortcut(QKeySequence(QKeySequence.StandardKey.HelpContents))
        self.act_help.triggered.connect(self.show_help)
        self.act_manual = QAction("Buku manual…", self)
        self.act_manual.setShortcut(QKeySequence("F1"))
        self.act_manual.triggered.connect(self.open_manual)
        self.act_about = QAction(f"Tentang {APP_NAME}", self)
        self.act_about.triggered.connect(self.show_about)
        menu_help.addAction(self.act_help)
        menu_help.addAction(self.act_manual)
        menu_help.addSeparator()
        menu_help.addAction(self.act_about)

        toolbar = QToolBar("Alat", self)
        toolbar.setObjectName("toolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        for name in ("selekt", "kotak", "poligon"):
            toolbar.addAction(self._tool_actions[name])
        toolbar.addSeparator()
        toolbar.addAction(self.act_zoom_out)
        toolbar.addAction(self.act_fit)
        toolbar.addAction(self.act_zoom_in)
        self.addToolBar(toolbar)

        self._class_shortcuts: list[QShortcut] = []
        for number in range(1, 10):
            shortcut = QShortcut(QKeySequence(str(number)), self)
            shortcut.activated.connect(lambda index=number - 1: self._activate_class_at(index))
            self._class_shortcuts.append(shortcut)

    # ------------------------------------------------------------------ tema

    def _apply_theme(self, key: str, announce: bool = True) -> None:
        palette = PALETTES.get(key, PALETTES[DEFAULT_KEY])
        self._palette_key = palette.key
        self._palette = palette
        self.setStyleSheet(stylesheet(palette))
        if hasattr(self, "_canvas"):
            self._canvas.apply_palette(palette)
        self.act_theme_dark.setChecked(palette.key == GELAP.key)
        self.act_theme_light.setChecked(palette.key == TERANG.key)
        self._settings.setValue("tema", palette.key)
        if announce:
            self.statusBar().showMessage(f"Tema {palette.label.lower()} dipakai.", 2500)

    def _restore_geometry(self) -> None:
        geometry = self._settings.value("geometri")
        if geometry is not None:
            self.restoreGeometry(geometry)

    # ----------------------------------------------------------------- proyek

    def open_project_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pilih folder proyek")
        if folder:
            self.open_project_path(Path(folder))

    def _last_project_folder(self) -> Path | None:
        stored = str(self._settings.value("proyek_terakhir", "") or "")
        if not stored:
            return None
        folder = Path(stored)
        return folder if (folder / "project.json").is_file() else None

    def new_project_dialog(self) -> None:
        dialog = NewProjectDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            project = Project.create(dialog.project_path, dialog.project_name)
        except ProjectError as exc:
            self._error("Proyek gagal dibuat", str(exc))
            return
        self.load_project(project)
        if not project.image_paths:
            self._show_canvas_message(
                f"Folder {project.images_dir} belum berisi gambar. "
                "Tambahkan berkas JPG atau PNG, lalu buka proyeknya kembali.",
                error=False,
            )

    def open_project_path(self, folder: Path) -> None:
        folder = Path(folder)
        if (folder / "project.json").is_file():
            try:
                project = Project.load(folder)
            except ProjectError as exc:
                self._error("Proyek tidak dapat dibuka", str(exc))
                return
        else:
            try:
                project = Project.create(folder, folder.name)
            except ProjectError as exc:
                self._error("Proyek tidak dapat dibuat", str(exc))
                return
        self.load_project(project)

    def load_project(self, project: Project) -> None:
        if not self.save_current():
            return
        self._project = project
        self._annotation = None
        self._current_index = -1
        self._history.clear()
        self.image_panel.set_project(project)
        self._refresh_classes()
        self._stack.setCurrentIndex(1)
        self.setWindowTitle(f"{WINDOW_TITLE} · {project.name}")
        self._settings.setValue("proyek_terakhir", str(project.root))
        self._mark_image_list()
        if project.image_paths:
            self.open_index(0)
        else:
            self._canvas.clear_image()
            self._show_canvas_message(
                f"Folder {project.images_dir} belum berisi gambar. "
                "Tambahkan berkas JPG atau PNG, lalu buka proyeknya kembali.",
                error=False,
            )
            self._update_status()
        self._update_actions()

    def _mark_image_list(self) -> None:
        if self._project is None:
            return
        counts: dict[int, int] = {}
        for index, path in enumerate(self._project.image_paths):
            if not self._project.has_annotation(path):
                continue
            try:
                counts[index] = len(self._project.load_annotation(path).shapes)
            except AnnotationError:
                continue
        self.image_panel.refresh_annotation_marks(counts)

    def _refresh_classes(self) -> None:
        if self._project is None:
            return
        names = self._project.class_names()
        if self._active_class not in names:
            self._active_class = names[0] if names else ""
        self.class_panel.set_classes(self._project.classes, self._active_class)
        self._canvas.set_active_class(self._active_class, self._color_for(self._active_class))

    # ----------------------------------------------------------------- gambar

    def _read_image(self, path: Path) -> tuple[QImage | None, str]:
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            return None, reader.errorString()
        return image, ""

    def open_index(self, index: int) -> None:
        if self._project is None:
            return
        paths = self._project.image_paths
        if not (0 <= index < len(paths)):
            return
        if index == self._current_index and self._annotation is not None:
            return
        if not self.save_current():
            return

        path = paths[index]
        image, error = self._read_image(path)
        self._current_index = index
        self.image_panel.set_current(index)

        if image is None:
            self._annotation = None
            self._history.clear()
            self._canvas.clear_image()
            self._show_canvas_message(
                f"Gambar tidak dapat dibuka: {path.name}\n{error or 'berkas tidak dikenali'}",
                error=True,
            )
            self._update_status()
            self._update_actions()
            return

        self._image_size = (image.width(), image.height())
        self._canvas.show_image(image)
        self._canvas_stack.setCurrentWidget(self._canvas)

        try:
            annotation = self._project.load_annotation(path, image.width(), image.height())
        except AnnotationError as exc:
            annotation = Annotation(
                image_name=path.name, width=image.width(), height=image.height()
            )
            backup_note = self._backup_broken_annotation(path)
            self._warn(
                "Anotasi tidak terbaca",
                f"{exc}\nGambar dibuka dengan anotasi kosong.{backup_note} "
                "Berkas lama tidak diubah sampai kamu menyimpan.",
            )

        annotation.width = annotation.width or image.width()
        annotation.height = annotation.height or image.height()
        self._annotation = annotation
        self._history.clear()
        self._refresh_annotation()
        self._dirty = False
        self._update_save_label()
        self._update_status()
        self._update_actions()
        self._canvas.setFocus()

    def step_image(self, delta: int) -> None:
        if self._project is None or not self._project.image_paths:
            return
        target = self._current_index + delta
        if 0 <= target < len(self._project.image_paths):
            self.open_index(target)

    def _backup_broken_annotation(self, image_path: Path) -> str:
        if self._project is None:
            return ""
        source = self._project.annotation_path(image_path)
        if not source.is_file():
            return ""
        backup = source.with_suffix(".rusak.json")
        try:
            shutil.copy2(source, backup)
        except OSError:
            return ""
        return f" Salinan berkas lama disimpan sebagai {backup.name}."

    def _refresh_annotation(self) -> None:
        if self._annotation is None:
            return
        shapes = self._annotation.shapes
        self._canvas.rebuild(shapes, self._color_for)
        self.shape_panel.set_shapes(shapes, self._color_for)
        self._mark_image_list_current()

    def _color_for(self, label: str) -> QColor:
        if self._project is None:
            return QColor("#E0654F")
        return QColor(self._project.color_for(label))

    # --------------------------------------------------------------- anotasi

    def _on_shape_created(self, shape: Shape) -> None:
        if self._annotation is None:
            return
        self._history.begin(self._annotation.shapes)
        width, height = self._image_size
        shape.clamp(width or 10**6, height or 10**6)
        self._annotation.shapes.append(shape)
        self._refresh_annotation()
        self._canvas.select_indices([len(self._annotation.shapes) - 1])
        self._mark_dirty()

    def _on_canvas_selection(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        indices = self._canvas.selected_indices()
        self.shape_panel.set_selection(indices)
        self._syncing = False
        self._update_status()
        self._update_actions()

    def _on_panel_selection(self, indices: list[int]) -> None:
        if self._syncing:
            return
        self._syncing = True
        self._canvas.select_indices(indices)
        self._syncing = False
        self._update_actions()

    def _on_edit_started(self) -> None:
        if self._annotation is not None:
            self._history.begin(self._annotation.shapes)

    def _on_edit_finished(self) -> None:
        if self._annotation is None:
            return
        self.shape_panel.set_shapes(self._annotation.shapes, self._color_for)
        self._canvas.select_indices(self._canvas.selected_indices())
        self._mark_dirty()

    def delete_selected(self) -> None:
        if self._annotation is None:
            return
        indices = sorted(set(self._canvas.selected_indices()) | set(self.shape_panel.selected_indices()))
        if not indices:
            self.statusBar().showMessage("Tidak ada objek yang dipilih.", 2500)
            return
        self._history.begin(self._annotation.shapes)
        for index in reversed(indices):
            if 0 <= index < len(self._annotation.shapes):
                del self._annotation.shapes[index]
        self._refresh_annotation()
        self._mark_dirty()
        self.statusBar().showMessage(f"{len(indices)} objek dihapus.", 2500)

    def clear_shapes(self) -> None:
        if self._annotation is None or not self._annotation.shapes:
            return
        if not self._confirm("Hapus semua objek", "Hapus semua objek pada gambar ini?"):
            return
        self._history.begin(self._annotation.shapes)
        self._annotation.shapes.clear()
        self._refresh_annotation()
        self._mark_dirty()

    def relabel_selected(self) -> None:
        if self._annotation is None or self._project is None:
            return
        indices = sorted(set(self._canvas.selected_indices()) | set(self.shape_panel.selected_indices()))
        if not indices:
            self.statusBar().showMessage("Pilih objek terlebih dahulu.", 2500)
            return
        names = self._project.class_names()
        if not names:
            return
        label, ok = QInputDialog.getItem(
            self, "Ganti label", "Label baru untuk objek terpilih:", names, 0, False
        )
        if not ok or not label:
            return
        self._history.begin(self._annotation.shapes)
        for index in indices:
            if 0 <= index < len(self._annotation.shapes):
                self._annotation.shapes[index].label = label
        self._refresh_annotation()
        self._mark_dirty()

    def undo(self) -> None:
        if self._annotation is None:
            return
        previous = self._history.undo(self._annotation.shapes)
        if previous is None:
            return
        self._annotation.shapes = previous
        self._refresh_annotation()
        self._mark_dirty()
        self._update_actions()

    def redo(self) -> None:
        if self._annotation is None:
            return
        following = self._history.redo(self._annotation.shapes)
        if following is None:
            return
        self._annotation.shapes = following
        self._refresh_annotation()
        self._mark_dirty()
        self._update_actions()

    def save_current(self, force: bool = False) -> bool:
        if self._project is None or self._annotation is None or self._current_index < 0:
            self._dirty = False
            return True
        if not self._dirty and not force:
            return True
        paths = self._project.image_paths
        if not (0 <= self._current_index < len(paths)):
            return True
        try:
            self._project.save_annotation(paths[self._current_index], self._annotation)
        except AnnotationError as exc:
            self._error("Anotasi gagal disimpan", str(exc))
            return False
        self._dirty = False
        self._update_save_label()
        self._mark_image_list_current()
        return True

    def _mark_image_list_current(self) -> None:
        if self._project is None or self._annotation is None:
            return
        paths = self._project.image_paths
        if not (0 <= self._current_index < len(paths)):
            return
        name = paths[self._current_index].name
        suffix = f"{len(self._annotation.shapes)} objek" if self._annotation.shapes else "kosong"
        self.image_panel.set_row_text(self._current_index, f"{name} · {suffix}")

    def _mark_dirty(self) -> None:
        self._dirty = True
        self._update_save_label()
        self._update_actions()
        self._autosave.start()

    def _update_save_label(self) -> None:
        if self._annotation is None:
            self._save_label.setText("")
            return
        self._save_label.setText("Belum tersimpan" if self._dirty else "Tersimpan")

    # ------------------------------------------------------------------ kelas

    def _activate_class_at(self, index: int) -> None:
        if self._project is None:
            return
        names = self._project.class_names()
        if 0 <= index < len(names):
            self._set_active_class(names[index])

    def _on_class_selected(self, name: str) -> None:
        self._set_active_class(name)

    def _set_active_class(self, name: str) -> None:
        if self._project is None or not name:
            return
        self._active_class = name
        self.class_panel.set_active(name)
        self._canvas.set_active_class(name, self._color_for(name))
        self.statusBar().showMessage(f"Kelas aktif: {name}", 2000)

    def add_class(self) -> None:
        if self._project is None:
            return
        dialog = ClassDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_class = dialog.result_class()
        if any(item.name == new_class.name for item in self._project.classes):
            self._warn("Nama sudah dipakai", f"Kelas {new_class.name} sudah ada.")
            return
        self._project.classes.append(new_class)
        self._save_project_metadata()
        self._active_class = new_class.name
        self._refresh_classes()
        self._refresh_annotation()

    def edit_class(self) -> None:
        if self._project is None:
            return
        current = self._project.find_class(self.class_panel.current_name())
        if current is None:
            return
        dialog = ClassDialog(self, current)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        updated = dialog.result_class()
        if updated.name != current.name and any(
            item.name == updated.name for item in self._project.classes
        ):
            self._warn("Nama sudah dipakai", f"Kelas {updated.name} sudah ada.")
            return
        old_name = current.name
        current.name = updated.name
        current.color = updated.color
        current.instance = updated.instance
        self._save_project_metadata()
        if self._annotation is not None and old_name != current.name:
            affected = [item for item in self._annotation.shapes if item.label == old_name]
            if affected and self._confirm(
                "Ganti label objek",
                f"Ada {len(affected)} objek di gambar ini memakai label {old_name}. "
                f"Ganti menjadi {current.name}?",
                accept="Ganti",
                reject="Biarkan",
            ):
                self._history.begin(self._annotation.shapes)
                for item in affected:
                    item.label = current.name
                self._mark_dirty()
        self._active_class = current.name
        self._refresh_classes()
        self._refresh_annotation()

    def delete_class(self) -> None:
        if self._project is None:
            return
        name = self.class_panel.current_name()
        if not name or len(self._project.classes) <= 1:
            return
        used = 0
        if self._annotation is not None:
            used = sum(1 for item in self._annotation.shapes if item.label == name)
        message = f"Hapus kelas {name} dari daftar?"
        if used:
            message += (
                f"\n\nAda {used} objek di gambar ini yang memakai label tersebut. "
                "Objeknya tetap tersimpan dengan label lama dan bisa diganti lewat "
                "menu Sunting."
            )
        if not self._confirm("Hapus kelas", message, accept="Hapus", reject="Batal"):
            return
        self._project.classes = [item for item in self._project.classes if item.name != name]
        self._save_project_metadata()
        self._active_class = self._project.class_names()[0]
        self._refresh_classes()
        self._refresh_annotation()

    def _save_project_metadata(self) -> None:
        if self._project is None:
            return
        try:
            self._project.save()
        except ProjectError as exc:
            self._error("Proyek gagal disimpan", str(exc))

    # ------------------------------------------------------------------ alat

    def _set_tool(self, name: str) -> None:
        tool = create_tool(self._canvas, name)
        self._tool_name = name
        self._canvas.set_tool(tool)
        action = self._tool_actions.get(name)
        if action is not None and not action.isChecked():
            action.setChecked(True)
        self._hint_label.setText(tool.hint)
        self._canvas.setFocus()

    # --------------------------------------------------------------- ekspor

    def _resolve_size(self, path: Path) -> tuple[int, int] | None:
        reader = QImageReader(str(path))
        size = reader.size()
        if size.isValid() and size.width() > 0 and size.height() > 0:
            return int(size.width()), int(size.height())
        image = reader.read()
        if image.isNull():
            return None
        return int(image.width()), int(image.height())

    def export_dataset(self) -> None:
        if self._project is None:
            return
        if not self.save_current():
            return
        dialog = ExportDialog(self._project, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        options = dialog.options()
        progress = QProgressDialog("Menyiapkan ekspor…", "Batal", 0, 100, self)
        progress.setWindowTitle("Ekspor dataset")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)

        def report(done: int, total: int, message: str) -> bool:
            progress.setMaximum(max(total, 1))
            progress.setValue(min(done, max(total, 1)))
            progress.setLabelText(message)
            QApplication.processEvents()
            return not progress.wasCanceled()

        try:
            result = export_project(
                self._project, options, size_resolver=self._resolve_size, progress=report
            )
        except ExportCancelled:
            self.statusBar().showMessage("Ekspor dibatalkan.", 4000)
            return
        except Exception as exc:  # noqa: BLE001 - tampilkan penyebabnya ke pengguna
            self._error("Ekspor gagal", str(exc))
            return
        finally:
            progress.close()

        lines = [
            f"Folder tujuan: {result.dest}",
            f"Gambar teranotasi: {result.images}",
            f"Objek: {result.shapes}",
            f"Berkas dibuat: {result.files}",
        ]
        if result.skipped:
            lines.append(f"Gambar tanpa ukuran terbaca, dilewati: {result.skipped}")
        if result.split_counts:
            splits = ", ".join(f"{name} {count}" for name, count in sorted(result.split_counts.items()))
            lines.append(f"Pembagian: {splits}")
        if result.per_class:
            per_class = ", ".join(f"{name} {count}" for name, count in sorted(result.per_class.items()))
            lines.append(f"Per kelas: {per_class}")
        if result.notes:
            lines.extend(["", *result.notes])
        InfoDialog("Ekspor selesai", "Ekspor selesai", "\n".join(lines), self).exec()

    def import_mask_folder(self) -> None:
        if self._project is None:
            return
        if not self.save_current():
            return
        dialog = MaskImportDialog(self._project, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        options = dialog.options()
        progress = QProgressDialog("Membaca mask…", "Batal", 0, 100, self)
        progress.setWindowTitle("Impor mask")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)

        def report(done: int, total: int, message: str) -> bool:
            progress.setMaximum(max(total, 1))
            progress.setValue(min(done, max(total, 1)))
            progress.setLabelText(message)
            QApplication.processEvents()
            return not progress.wasCanceled()

        try:
            result = import_mask_files(
                self._project, options, size_resolver=self._resolve_size, progress=report
            )
        except ImportCancelled:
            self.statusBar().showMessage("Impor dibatalkan.", 4000)
            return
        except Exception as exc:  # noqa: BLE001
            self._error("Impor gagal", str(exc))
            return
        finally:
            progress.close()

        current = self._current_index
        if current >= 0:
            self._annotation = None
            self.open_index(current)
        self._mark_image_list()
        lines = [
            f"Mask cocok: {result.matched} dari {result.images} gambar",
            f"Poligon dibuat: {result.shapes}",
        ]
        if result.missing:
            lines.append(f"Gambar tanpa mask: {result.missing}")
        if result.notes:
            lines.extend(["", *result.notes])
        InfoDialog("Impor selesai", "Impor mask selesai", "\n".join(lines), self).exec()

    # -------------------------------------------------------------------- AI

    def _load_ai_settings(self) -> AiSettings:
        def read(key: str, default: str) -> str:
            return str(self._settings.value(f"ai/{key}", default))

        def read_float(key: str, default: float) -> float:
            try:
                return float(self._settings.value(f"ai/{key}", default))
            except (TypeError, ValueError):
                return default

        return AiSettings(
            api_key=read("api_key", ""),
            api_url=read("api_url", "") or AiSettings().api_url,
            model_id=read("model_id", "") or AiSettings().model_id,
            confidence=read_float("confidence", 0.4),
            overlap=read_float("overlap", 0.3),
        )

    def _save_ai_settings(self) -> None:
        self._settings.setValue("ai/api_key", self._ai.api_key)
        self._settings.setValue("ai/api_url", self._ai.api_url)
        self._settings.setValue("ai/model_id", self._ai.model_id)
        self._settings.setValue("ai/confidence", self._ai.confidence)
        self._settings.setValue("ai/overlap", self._ai.overlap)
        self._settings.sync()

    def show_ai_settings(self) -> None:
        dialog = AiSettingsDialog(self._ai, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._ai = dialog.settings()
        self._save_ai_settings()
        self.statusBar().showMessage("Pengaturan AI disimpan.", 3000)
        self._update_actions()

    def detect_with_ai(self) -> None:
        if self._project is None or self._annotation is None or self._current_index < 0:
            return
        if not self._ai.configured:
            self.show_ai_settings()
            if not self._ai.configured:
                return

        paths = self._project.image_paths
        if not (0 <= self._current_index < len(paths)):
            return
        image_path = paths[self._current_index]

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.statusBar().showMessage(f"Mendeteksi {image_path.name} lewat AI…")
        try:
            result = infer_image(image_path, self._ai)
        except AiError as exc:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            self._error("Deteksi AI gagal", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - tampilkan penyebabnya ke pengguna
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            self._error("Deteksi AI gagal", str(exc))
            return
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

        self.statusBar().clearMessage()
        if not result.predictions:
            self._warn(
                "Tidak ada objek terdeteksi",
                f"Model {self._ai.model_id} tidak menemukan objek pada {image_path.name} "
                f"pada ambang keyakinan {self._ai.confidence:.2f}. "
                "Turunkan ambang di Pengaturan AI bila objeknya kecil atau samar.",
            )
            return

        class_names = self._project.class_names()
        shapes: list[Shape] = []
        unknown: dict[str, int] = {}
        for item in result.predictions:
            label = match_class(item.label, class_names)
            if label not in class_names:
                unknown[label] = unknown.get(label, 0) + 1
            shape = Shape(label=label, kind=item.kind, points=[list(p) for p in item.points])
            shape.clamp(result.image_width or self._image_size[0], result.image_height or self._image_size[1])
            if shape.is_valid():
                shapes.append(shape)

        if not shapes:
            self._warn(
                "Hasil AI tidak bisa dipakai",
                "Model mengembalikan objek, tetapi tidak ada yang bisa disimpan sebagai "
                "kotak atau poligon yang sah.",
            )
            return

        self._history.begin(self._annotation.shapes)
        self._annotation.shapes = list(self._annotation.shapes) + shapes
        self._refresh_annotation()
        self._canvas.select_indices(
            list(range(len(self._annotation.shapes) - len(shapes), len(self._annotation.shapes)))
        )
        self._mark_dirty()
        self._update_actions()

        boxes = sum(1 for shape in shapes if shape.kind == "rect")
        polygons = len(shapes) - boxes
        lines = [
            f"Gambar: {image_path.name}",
            f"Objek ditambahkan: {len(shapes)}",
        ]
        if polygons:
            lines.append(f"Poligon: {polygons}")
        if boxes:
            lines.append(f"Kotak: {boxes}")
        if result.skipped:
            lines.append(f"Objek dilewati karena tidak lengkap: {result.skipped}")
        if unknown:
            detail = ", ".join(f"{name} ({count})" for name, count in sorted(unknown.items()))
            lines.append("")
            lines.append(f"Label di luar daftar kelas: {detail}")
            lines.append("Objek tetap disimpan dan bisa diganti lewat Sunting, Ganti label.")
        lines.extend(["", "Periksa dan koreksi hasilnya sebelum diekspor."])
        InfoDialog("Deteksi AI selesai", "Deteksi AI selesai", "\n".join(lines), self).exec()

    # ---------------------------------------------------------------- status

    def _on_zoom_changed(self, zoom: float) -> None:
        self._zoom_label.setText(f"{zoom * 100:.0f}%")

    def _on_cursor_moved(self, x: float, y: float) -> None:
        if x < 0 or y < 0:
            self._coord_label.setText("")
        else:
            self._coord_label.setText(f"{x:.0f}, {y:.0f}")

    def _update_status(self) -> None:
        self._zoom_label.setText(f"{self._canvas.zoom * 100:.0f}%")
        if self._annotation is None:
            self._count_label.setText("")
        else:
            self._count_label.setText(f"{len(self._annotation.shapes)} objek")
        self._update_save_label()

    def _update_actions(self) -> None:
        has_project = self._project is not None
        has_image = self._annotation is not None
        self.act_save.setEnabled(has_image)
        self.act_export.setEnabled(has_project)
        self.act_import.setEnabled(has_project)
        self.act_stats.setEnabled(has_project)
        self.act_undo.setEnabled(has_image and self._history.can_undo)
        self.act_redo.setEnabled(has_image and self._history.can_redo)
        self.act_delete.setEnabled(has_image)
        self.act_clear.setEnabled(has_image and bool(self._annotation and self._annotation.shapes))
        self.act_relabel.setEnabled(has_image)
        self.act_ai_detect.setEnabled(has_image)
        self.act_ai_settings.setEnabled(True)
        self.act_prev.setEnabled(has_project and self._current_index > 0)
        self.act_next.setEnabled(
            has_project
            and self._project is not None
            and self._current_index < len(self._project.image_paths) - 1
        )
        self._hint_label.setVisible(has_project)
        for label in (self._coord_label, self._count_label, self._zoom_label, self._save_label):
            label.setVisible(has_image)

    def _show_canvas_message(self, text: str, error: bool = False) -> None:
        self._message_label.setText(text)
        self._message_label.setProperty("role", "danger" if error else "muted")
        self._message_label.style().unpolish(self._message_label)
        self._message_label.style().polish(self._message_label)
        self._canvas_stack.setCurrentWidget(self._message_page)

    # ------------------------------------------------------------------ info

    def show_project_summary(self) -> None:
        if self._project is None:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            stats = self._project.stats()
        finally:
            QApplication.restoreOverrideCursor()
        lines = [
            f"Proyek: {self._project.name}",
            f"Folder: {self._project.root}",
            "",
            f"Gambar: {stats.images}",
            f"Sudah dianotasi: {stats.annotated}",
            f"Belum dianotasi: {stats.remaining}",
            f"Gambar tanpa objek: {stats.empty}",
            f"Total objek: {stats.shapes}",
        ]
        if stats.per_class:
            lines.append("")
            lines.append("Per kelas:")
            for name, count in sorted(stats.per_class.items()):
                lines.append(f"  {name}: {count}")
        InfoDialog("Ringkasan proyek", "Ringkasan proyek", "\n".join(lines), self).exec()

    def show_help(self) -> None:
        body = (
            "Membuat objek\n"
            "  R lalu tarik: kotak. Lepas tombol untuk selesai.\n"
            "  P lalu klik: poligon. Klik titik pertama atau Enter untuk menutup.\n"
            "  Backspace: hapus titik terakhir. Esc: batalkan.\n\n"
            "Mengubah objek\n"
            "  V: pilih. Tarik bagian dalam untuk memindah, tarik titik sudut untuk mengubah.\n"
            "  Delete: hapus objek terpilih. Ctrl+Shift+Delete: hapus semua.\n"
            "  Ctrl+Z: urungkan. Ctrl+Shift+Z atau Ctrl+Y: ulangi.\n\n"
            "Navigasi\n"
            "  A / D: gambar sebelumnya atau berikutnya.\n"
            "  1 sampai 9: pindah kelas aktif.\n"
            "  Roda mouse: zoom. Space atau tombol tengah: geser kanvas.\n"
            "  F: sesuaikan layar. Ctrl+0: ukuran asli.\n\n"
            "Berkas\n"
            "  Ctrl+S: simpan. Anotasi juga tersimpan otomatis setelah berhenti mengetik.\n"
            "  Ctrl+E: ekspor dataset. Ctrl+I: impor mask menjadi poligon.\n\n"
            "AI Deteksi\n"
            "  Ctrl+Shift+A: deteksi objek pada gambar ini lewat Roboflow, lalu koreksi hasilnya.\n"
            "  Alat, Pengaturan AI: isi API key dan ID model. Kunci disimpan di setelan aplikasi.\n\n"
            "  F1: buku manual lengkap di peramban."
        )
        InfoDialog("Panduan singkat", "Panduan singkat", body, self).exec()

    def _manual_candidates(self) -> list[Path]:
        data_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        candidates = [
            Path(__file__).resolve().parents[3] / "docs" / "manual.html",
            Path.cwd() / "docs" / "manual.html",
            Path(sys.executable).resolve().parent / "docs" / "manual.html",
        ]
        if data_dir:
            candidates.append(Path(data_dir) / "docs" / "manual.html")
        return candidates

    def open_manual(self) -> None:
        for candidate in self._manual_candidates():
            if candidate.is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(candidate)))
                return
        self._warn(
            "Buku manual tidak ditemukan",
            "Berkas docs/manual.html tidak ada di dekat aplikasi. Salinan manualnya ada di "
            "repositori proyek, folder docs. Panduan singkat di menu Bantuan tetap bisa dipakai.",
        )

    def show_about(self) -> None:
        body = (
            f"{APP_NAME} {APP_VERSION}\n"
            f"{APP_TAGLINE}\n"
            f"{PROJECT_FAMILY}\n\n"
            "Dibangun dengan Python, PySide6, dan OpenCV.\n"
            "Format anotasi per gambar memakai struktur JSON LabelMe, sehingga berkasnya "
            "masih bisa dibuka di LabelMe."
        )
        InfoDialog(f"Tentang {APP_NAME}", APP_NAME, body, self).exec()

    # ------------------------------------------------------------------ pesan

    def _confirm(self, title: str, text: str, accept: str = "Ya", reject: str = "Batal") -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        accept_button = box.addButton(accept, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(reject, QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is accept_button

    def _warn(self, title: str, text: str) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        box.addButton("Mengerti", QMessageBox.ButtonRole.AcceptRole)
        box.exec()

    def _error(self, title: str, text: str) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle(title)
        box.setText(text)
        box.addButton("Tutup", QMessageBox.ButtonRole.AcceptRole)
        box.exec()

    # ------------------------------------------------------------------ tutup

    def closeEvent(self, event) -> None:
        if not self.save_current():
            event.ignore()
            return
        self._settings.setValue("geometri", self.saveGeometry())
        super().closeEvent(event)

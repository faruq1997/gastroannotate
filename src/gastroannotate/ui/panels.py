"""Panel samping: daftar gambar, daftar kelas, dan daftar objek."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRectF, QSize, Qt, QThreadPool, QRunnable, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.annotation import KIND_RECT, Shape
from ..core.project import AnnotationClass, Project


def color_chip(color: str, size: int = 12) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(color))
    painter.setPen(QPen(QColor(0, 0, 0, 90), 1))
    painter.drawRoundedRect(QRectF(0.5, 0.5, size - 1, size - 1), 3, 3)
    painter.end()
    return QIcon(pixmap)


class ClassPanel(QFrame):
    class_selected = Signal(str)
    add_requested = Signal()
    edit_requested = Signal()
    delete_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._syncing = False
        self._names: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Kelas objek")
        title.setProperty("role", "section")
        header.addWidget(title)
        header.addStretch(1)
        self._count = QLabel("0")
        self._count.setProperty("role", "muted")
        header.addWidget(self._count)
        layout.addLayout(header)

        self._list = QListWidget()
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list.setIconSize(QSize(12, 12))
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._list.currentRowChanged.connect(self._on_row_changed)
        self._list.itemDoubleClicked.connect(lambda _item: self.edit_requested.emit())
        layout.addWidget(self._list, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self._add = QPushButton("Tambah")
        self._add.clicked.connect(self.add_requested)
        self._edit = QPushButton("Ubah")
        self._edit.clicked.connect(self.edit_requested)
        self._edit.setEnabled(False)
        self._remove = QPushButton("Hapus")
        self._remove.setProperty("role", "danger")
        self._remove.clicked.connect(self.delete_requested)
        self._remove.setEnabled(False)
        for button in (self._add, self._edit, self._remove):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        hint = QLabel("Tekan 1 sampai 9 untuk pindah kelas.")
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.setMinimumWidth(220)

    def set_classes(self, classes: list[AnnotationClass], active: str) -> None:
        self._syncing = True
        self._list.clear()
        self._names = [item.name for item in classes]
        for index, item in enumerate(classes):
            prefix = f"{index + 1}. " if index < 9 else ""
            entry = QListWidgetItem(color_chip(item.color), f"{prefix}{item.name}")
            entry.setData(Qt.ItemDataRole.UserRole, item.name)
            entry.setToolTip(f"Kelas {item.name}")
            self._list.addItem(entry)
        self._count.setText(str(len(classes)))
        self._syncing = False
        self.set_active(active)

    def set_active(self, name: str) -> None:
        self._syncing = True
        row = self._names.index(name) if name in self._names else -1
        self._list.setCurrentRow(row)
        self._syncing = False
        self._edit.setEnabled(row >= 0)
        self._remove.setEnabled(row >= 0 and len(self._names) > 1)

    def current_name(self) -> str:
        row = self._list.currentRow()
        return self._names[row] if 0 <= row < len(self._names) else ""

    def _on_row_changed(self, row: int) -> None:
        if self._syncing or not (0 <= row < len(self._names)):
            return
        self._edit.setEnabled(True)
        self._remove.setEnabled(len(self._names) > 1)
        self.class_selected.emit(self._names[row])


class ShapePanel(QWidget):
    selection_changed = Signal(list)
    delete_requested = Signal()

    def __init__(self, palette=None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._syncing = False
        self._palette = palette

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Objek pada gambar ini")
        title.setProperty("role", "section")
        header.addWidget(title)
        header.addStretch(1)
        self._count = QLabel("0")
        self._count.setProperty("role", "muted")
        header.addWidget(self._count)
        layout.addLayout(header)

        self._list = QListWidget()
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._list.setIconSize(QSize(12, 12))
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._list.itemSelectionChanged.connect(self._on_selection_changed)

        self._empty = QLabel(
            "Belum ada objek. Pilih alat Kotak atau Poligon, lalu tarik di atas gambar."
        )
        self._empty.setProperty("role", "muted")
        self._empty.setWordWrap(True)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._stacked = QStackedWidget()
        self._stacked.addWidget(self._list)
        self._stacked.addWidget(self._empty)
        self._stacked.setCurrentWidget(self._empty)
        layout.addWidget(self._stacked, 1)

        self._delete = QPushButton("Hapus objek terpilih")
        self._delete.setProperty("role", "danger")
        self._delete.setEnabled(False)
        self._delete.clicked.connect(self.delete_requested)
        layout.addWidget(self._delete)

        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)

    def set_shapes(self, shapes: list[Shape], color_for) -> None:
        self._syncing = True
        self._list.clear()
        for index, shape in enumerate(shapes):
            kind = "kotak" if shape.kind == KIND_RECT else "poligon"
            area = f"{shape.area():,.0f}".replace(",", ".")
            text = f"{shape.label} · {kind} · {area} px²"
            item = QListWidgetItem(color_chip(color_for(shape.label)), text)
            item.setData(Qt.ItemDataRole.UserRole, index)
            self._list.addItem(item)
        self._count.setText(str(len(shapes)))
        self._syncing = False
        self._delete.setEnabled(False)
        self._stacked.setCurrentWidget(self._list if shapes else self._empty)

    def set_selection(self, indices: list[int]) -> None:
        self._syncing = True
        self._list.clearSelection()
        wanted = set(indices)
        for row in range(self._list.count()):
            item = self._list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) in wanted:
                item.setSelected(True)
        self._syncing = False
        self._delete.setEnabled(bool(indices))

    def selected_indices(self) -> list[int]:
        return [
            int(item.data(Qt.ItemDataRole.UserRole))
            for item in self._list.selectedItems()
            if item.data(Qt.ItemDataRole.UserRole) is not None
        ]

    def _on_selection_changed(self) -> None:
        if self._syncing:
            return
        indices = self.selected_indices()
        self._delete.setEnabled(bool(indices))
        self.selection_changed.emit(indices)


class _ThumbSignals(QObject):
    done = Signal(str, QImage)


class _ThumbTask(QRunnable):
    def __init__(self, path: Path, signals: _ThumbSignals, height: int = 44) -> None:
        super().__init__()
        self.path = path
        self.signals = signals
        self.height = height

    def run(self) -> None:
        reader = QImageReader(str(self.path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and size.height() > 0:
            scale = self.height / size.height()
            reader.setScaledSize(
                QSize(max(int(size.width() * scale), 1), max(int(self.height), 1))
            )
        image = reader.read()
        if image.isNull():
            return
        self.signals.done.emit(str(self.path), image)


class ImagePanel(QFrame):
    image_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._project: Project | None = None
        self._paths: list[Path] = []
        self._rows: dict[str, QListWidgetItem] = {}
        self._pending: dict[str, _ThumbSignals] = {}
        self._syncing = False
        self._pool = QThreadPool.globalInstance()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Gambar")
        title.setProperty("role", "section")
        header.addWidget(title)
        header.addStretch(1)
        self._count = QLabel("0")
        self._count.setProperty("role", "muted")
        header.addWidget(self._count)
        layout.addLayout(header)

        self._list = QListWidget()
        self._list.setIconSize(QSize(58, 40))
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._list.setUniformItemSizes(True)
        self._list.setSpacing(1)
        self._list.currentRowChanged.connect(self._on_row_changed)
        self._list.verticalScrollBar().valueChanged.connect(self._queue_visible)

        self._empty = QLabel("Folder gambar masih kosong. Tambahkan berkas JPG atau PNG.")
        self._empty.setProperty("role", "muted")
        self._empty.setWordWrap(True)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._stacked = QStackedWidget()
        self._stacked.addWidget(self._list)
        self._stacked.addWidget(self._empty)
        self._stacked.setCurrentWidget(self._empty)
        layout.addWidget(self._stacked, 1)

        self.setMinimumWidth(240)

    def set_project(self, project: Project | None) -> None:
        self._project = project
        self._list.clear()
        self._rows.clear()
        self._pending.clear()
        self._paths = list(project.image_paths) if project else []
        self._count.setText(str(len(self._paths)))
        self._stacked.setCurrentWidget(self._list if self._paths else self._empty)
        for index, path in enumerate(self._paths):
            item = QListWidgetItem(path.name)
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setToolTip(str(path))
            self._list.addItem(item)
            self._rows[str(path)] = item
        if self._paths:
            self._queue_visible()

    def set_current(self, index: int) -> None:
        self._syncing = True
        self._list.setCurrentRow(index)
        self._syncing = False
        if 0 <= index < self._list.count():
            self._list.scrollToItem(self._list.item(index), QAbstractItemView.ScrollHint.EnsureVisible)

    def set_row_text(self, index: int, text: str) -> None:
        if not (0 <= index < self._list.count()):
            return
        item = self._list.item(index)
        if item is not None:
            item.setText(text)

    def refresh_annotation_marks(self, counts: dict[int, int]) -> None:
        """Tandai setiap baris dengan jumlah objek, atau kosong bila 0."""
        for index, path in enumerate(self._paths):
            if index >= self._list.count():
                break
            item = self._list.item(index)
            if item is None:
                continue
            if index in counts:
                count = counts[index]
                suffix = f" · {count} objek" if count else " · kosong"
            else:
                suffix = ""
            item.setText(path.name + suffix)

    def _on_row_changed(self, row: int) -> None:
        if self._syncing or row < 0:
            return
        self.image_selected.emit(row)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._queue_visible()

    def _queue_visible(self) -> None:
        count = self._list.count()
        if count == 0:
            return
        item = self._list.itemAt(QPoint(0, 0))
        start = item.row() if item is not None else 0
        row_height = max(self._list.sizeHintForRow(0), 20)
        visible = max(1, self._list.viewport().height() // row_height)
        end = min(count - 1, start + visible + 6)
        for row in range(max(start - 2, 0), end + 1):
            self._queue(row)

    def _queue(self, row: int) -> None:
        if not (0 <= row < len(self._paths)):
            return
        path = self._paths[row]
        key = str(path)
        item = self._rows.get(key)
        if item is None or not item.icon().isNull() or key in self._pending:
            return
        signals = _ThumbSignals()
        signals.done.connect(self._on_thumb)
        self._pending[key] = signals
        self._pool.start(_ThumbTask(path, signals))

    def _on_thumb(self, path: str, image: QImage) -> None:
        self._pending.pop(path, None)
        item = self._rows.get(path)
        if item is None:
            return
        pixmap = QPixmap.fromImage(image)
        item.setIcon(QIcon(pixmap))

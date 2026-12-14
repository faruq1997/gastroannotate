"""Kanvas anotasi: gambar, zoom, geser, dan gambar bentuk baru.

Sistem koordinat scene sama dengan koordinat piksel gambar asli, jadi tidak
ada konversi koordinat saat menyimpan.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView

from ..core.annotation import KIND_POLYGON, KIND_RECT, Shape
from .items import ShapeItem
from .theme import Palette

MIN_ZOOM = 0.04
MAX_ZOOM = 16.0


class CanvasView(QGraphicsView):
    shape_created = Signal(object)
    selection_changed = Signal()
    zoom_changed = Signal(float)
    edit_started = Signal()
    edit_finished = Signal()
    cursor_moved = Signal(float, float)

    def __init__(self, palette: Palette, parent=None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setBackgroundBrush(QColor(palette.canvas))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._pixmap_item = self._scene.addPixmap(QPixmap())
        self._pixmap_item.setZValue(0)
        self._pixmap_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)

        self._draft_item = QGraphicsPathItem()
        self._draft_item.setZValue(1000)
        self._scene.addItem(self._draft_item)

        self._marker_item = QGraphicsEllipseItem()
        self._marker_item.setZValue(1001)
        self._marker_item.setVisible(False)
        self._scene.addItem(self._marker_item)

        self._items: list[ShapeItem] = []
        self._image_rect = QRectF()
        self._zoom = 1.0
        self._tool = None
        self._active_label = ""
        self._active_color = QColor("#E0654F")

        self._draft_kind: str | None = None
        self._draft_points: list[QPointF] = []
        self._draft_cursor = QPointF()

        self._space = False
        self._pan_origin: QPointF | None = None
        self._pan_scroll = (0, 0)

        self._scene.selectionChanged.connect(self.selection_changed)

    # ------------------------------------------------------------------ tema

    def apply_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.setBackgroundBrush(QColor(palette.canvas))
        self._refresh_draft()

    # ----------------------------------------------------------------- gambar

    def show_image(self, image: QImage) -> None:
        pixmap = QPixmap.fromImage(image)
        self._pixmap_item.setPixmap(pixmap)
        self._image_rect = QRectF(0.0, 0.0, float(pixmap.width()), float(pixmap.height()))
        self._scene.setSceneRect(self._image_rect)
        self.fit_to_window()

    def clear_image(self) -> None:
        self._pixmap_item.setPixmap(QPixmap())
        self._image_rect = QRectF()
        self._scene.setSceneRect(QRectF(0.0, 0.0, 1.0, 1.0))
        self.rebuild([], None)

    @property
    def has_image(self) -> bool:
        return not self._image_rect.isEmpty()

    # ------------------------------------------------------------------ objek

    def rebuild(
        self,
        shapes: list[Shape],
        color_for: Callable[[str], QColor] | None,
    ) -> None:
        self._scene.blockSignals(True)
        for item in self._items:
            self._scene.removeItem(item)
        self._items.clear()
        for index, shape in enumerate(shapes):
            color = color_for(shape.label) if color_for else self._active_color
            item = ShapeItem(shape, color)
            item.set_zoom(self._zoom)
            item.setZValue(10 + index * 0.001)
            item.edit_started.connect(self.edit_started)
            item.edit_finished.connect(self.edit_finished)
            self._scene.addItem(item)
            self._items.append(item)
        self._scene.blockSignals(False)
        self.selection_changed.emit()

    def set_active_class(self, label: str, color: QColor) -> None:
        self._active_label = label
        self._active_color = QColor(color)
        self._refresh_draft()

    def select_indices(self, indices: list[int]) -> None:
        self._scene.blockSignals(True)
        self._scene.clearSelection()
        for index in indices:
            if 0 <= index < len(self._items):
                self._items[index].setSelected(True)
        self._scene.blockSignals(False)
        self.selection_changed.emit()

    def selected_indices(self) -> list[int]:
        return [index for index, item in enumerate(self._items) if item.isSelected()]

    # ------------------------------------------------------------------- alat

    def set_tool(self, tool) -> None:
        if self._tool is not None:
            self._tool.deactivate()
        self._tool = tool
        if tool is not None:
            tool.activate()
            self.viewport().setCursor(tool.cursor)
        else:
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    @property
    def tool(self):
        return self._tool

    # ------------------------------------------------------------------ zoom

    @property
    def zoom(self) -> float:
        return self._zoom

    def fit_to_window(self) -> None:
        if self._image_rect.isEmpty():
            return
        viewport = self.viewport().size()
        if viewport.width() <= 10 or viewport.height() <= 10:
            return
        scale_x = viewport.width() / max(self._image_rect.width(), 1.0)
        scale_y = viewport.height() / max(self._image_rect.height(), 1.0)
        target = min(scale_x, scale_y) * 0.97
        self.centerOn(self._image_rect.center())
        self._set_zoom(target, center=True)

    def zoom_in(self) -> None:
        self._set_zoom(self._zoom * 1.25, center=True)

    def zoom_out(self) -> None:
        self._set_zoom(self._zoom / 1.25, center=True)

    def actual_size(self) -> None:
        self._set_zoom(1.0, center=True)

    def _set_zoom(self, target: float, center: bool = False) -> None:
        target = min(max(target, MIN_ZOOM), MAX_ZOOM)
        if abs(target - self._zoom) < 1e-6:
            return
        factor = target / self._zoom
        previous = self.transformationAnchor()
        if center:
            self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.scale(factor, factor)
        if center:
            self.setTransformationAnchor(previous)
        self._zoom = target
        for item in self._items:
            item.set_zoom(self._zoom)
        self._refresh_draft()
        self.zoom_changed.emit(self._zoom)

    # ------------------------------------------------------------------ draft

    def begin_draft(self, kind: str, position: QPointF) -> None:
        if self._image_rect.isEmpty():
            return
        self._draft_kind = kind
        self._draft_points = [self._clamp(position)]
        self._draft_cursor = self._draft_points[0]
        self._refresh_draft()

    def add_draft_point(self, position: QPointF) -> None:
        if self._draft_kind is None:
            return
        self._draft_points.append(self._clamp(position))
        self._draft_cursor = self._draft_points[-1]
        self._refresh_draft()

    def update_draft_cursor(self, position: QPointF) -> None:
        if self._draft_kind is None:
            return
        self._draft_cursor = self._clamp(position)
        self._refresh_draft()

    def remove_last_draft_point(self) -> None:
        if self._draft_kind != KIND_POLYGON or not self._draft_points:
            return
        self._draft_points.pop()
        if self._draft_points:
            self._draft_cursor = self._draft_points[-1]
        self._refresh_draft()

    @property
    def draft_active(self) -> bool:
        return self._draft_kind is not None

    @property
    def draft_point_count(self) -> int:
        return len(self._draft_points)

    def near_first_point(self, position: QPointF, pixels: float = 12.0) -> bool:
        if not self._draft_points:
            return False
        first = self._draft_points[0]
        distance = ((first.x() - position.x()) ** 2 + (first.y() - position.y()) ** 2) ** 0.5
        return distance <= pixels / max(self._zoom, 1e-6)

    def cancel_draft(self) -> None:
        self._draft_kind = None
        self._draft_points = []
        self._draft_item.setPath(QPainterPath())
        self._marker_item.setVisible(False)

    def finish_draft(self) -> Shape | None:
        kind = self._draft_kind
        if kind is None:
            return None
        points: list[list[float]] = []
        if kind == KIND_RECT:
            first = self._draft_points[0] if self._draft_points else self._draft_cursor
            points = [
                [float(first.x()), float(first.y())],
                [float(self._draft_cursor.x()), float(self._draft_cursor.y())],
            ]
        else:
            for position in self._draft_points:
                candidate = [float(position.x()), float(position.y())]
                if points and abs(points[-1][0] - candidate[0]) < 0.01 and abs(
                    points[-1][1] - candidate[1]
                ) < 0.01:
                    continue
                points.append(candidate)
        shape = Shape(label=self._active_label, kind=kind, points=points)
        if kind == KIND_RECT:
            shape.normalize()
        self.cancel_draft()
        if not shape.is_valid():
            return None
        self.shape_created.emit(shape)
        return shape

    def _clamp(self, position: QPointF) -> QPointF:
        if self._image_rect.isEmpty():
            return position
        return QPointF(
            min(max(position.x(), self._image_rect.left()), self._image_rect.right()),
            min(max(position.y(), self._image_rect.top()), self._image_rect.bottom()),
        )

    def _refresh_draft(self) -> None:
        if self._draft_kind is None or not self._draft_points:
            self._draft_item.setPath(QPainterPath())
            self._marker_item.setVisible(False)
            return

        path = QPainterPath()
        if self._draft_kind == KIND_RECT:
            first = self._draft_points[0]
            cursor = self._draft_cursor
            rect = QRectF(first, cursor).normalized()
            path.addRect(rect)
            self._marker_item.setVisible(False)
        else:
            polygon = QPolygonF(self._draft_points + [self._draft_cursor])
            path.addPolygon(polygon)
            if len(self._draft_points) >= 2:
                self._marker_item.setRect(
                    QRectF(
                        self._draft_points[0].x() - 4.0 / self._zoom,
                        self._draft_points[0].y() - 4.0 / self._zoom,
                        8.0 / self._zoom,
                        8.0 / self._zoom,
                    )
                )
                self._marker_item.setPen(QPen(QColor(self._palette.accent), 0))
                self._marker_item.setBrush(QColor(self._palette.accent))
                self._marker_item.setVisible(True)
            else:
                self._marker_item.setVisible(False)

        color = QColor(self._active_color)
        pen = QPen(color)
        pen.setWidthF(1.7)
        pen.setCosmetic(True)
        pen.setStyle(Qt.PenStyle.DashLine)
        fill = QColor(color)
        fill.setAlpha(30)
        self._draft_item.setPen(pen)
        self._draft_item.setBrush(fill)
        self._draft_item.setPath(path)

    # ---------------------------------------------------------------- peristiwa

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self._image_rect.isEmpty() and (
            event.button() == Qt.MouseButton.MiddleButton
            or (self._space and event.button() == Qt.MouseButton.LeftButton)
        ):
            self._pan_origin = event.position()
            self._pan_scroll = (
                self.horizontalScrollBar().value(),
                self.verticalScrollBar().value(),
            )
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        if self._tool is not None and event.button() == Qt.MouseButton.LeftButton:
            if self._tool.mouse_press(self.mapToScene(event.position().toPoint()), event):
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        scene_position = self.mapToScene(event.position().toPoint())
        self.cursor_moved.emit(scene_position.x(), scene_position.y())

        if self._pan_origin is not None:
            delta = event.position() - self._pan_origin
            self.horizontalScrollBar().setValue(self._pan_scroll[0] - int(delta.x()))
            self.verticalScrollBar().setValue(self._pan_scroll[1] - int(delta.y()))
            event.accept()
            return

        if self._tool is not None:
            if self._tool.mouse_move(scene_position, event):
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._pan_origin is not None and event.button() in (
            Qt.MouseButton.MiddleButton,
            Qt.MouseButton.LeftButton,
        ):
            self._pan_origin = None
            self.viewport().setCursor(
                self._tool.cursor if self._tool is not None else Qt.CursorShape.ArrowCursor
            )
            event.accept()
            return

        if self._tool is not None and event.button() == Qt.MouseButton.LeftButton:
            if self._tool.mouse_release(self.mapToScene(event.position().toPoint()), event):
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._tool is not None and event.button() == Qt.MouseButton.LeftButton:
            if self._tool.double_click(self.mapToScene(event.position().toPoint()), event):
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = True
            if self._image_rect.width() > self.viewport().width() or (
                self._image_rect.height() > self.viewport().height()
            ):
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        if self._tool is not None and self._tool.key_press(event):
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_draft()
            self._scene.clearSelection()
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = False
            self.viewport().setCursor(
                self._tool.cursor if self._tool is not None else Qt.CursorShape.ArrowCursor
            )
            event.accept()
            return
        super().keyReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._image_rect.isEmpty():
            return
        delta = event.angleDelta().y()
        if delta == 0:
            return
        self._set_zoom(self._zoom * (1.2 if delta > 0 else 1 / 1.2))
        event.accept()

    def leaveEvent(self, event) -> None:
        self.cursor_moved.emit(-1.0, -1.0)
        super().leaveEvent(event)


__all__ = ["CanvasView", "MIN_ZOOM", "MAX_ZOOM"]

"""Item grafis untuk satu objek anotasi.

Satu objek = satu item. Qt yang menangani pemilihan, hit-test, dan
perpindahan, sementara item ini menangani gambar ulang dan titik sudut.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsItem, QGraphicsObject

from ..core.annotation import KIND_RECT, Shape

HANDLE_PX = 7.0
HIT_PX = 9.0
MARGIN_PX = 16.0


class ShapeItem(QGraphicsObject):
    edit_started = Signal()
    edit_finished = Signal()

    def __init__(self, shape: Shape, color: QColor, parent: QGraphicsItem | None = None) -> None:
        super().__init__(parent)
        self.shape = shape
        self._color = QColor(color)
        self._scale = 1.0
        self._drag_handle: int | None = None
        self._moving = False
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(10)

    # ------------------------------------------------------------- geometri

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def set_zoom(self, scale: float) -> None:
        scale = max(float(scale), 1e-4)
        if abs(scale - self._scale) < 1e-6:
            return
        self.prepareGeometryChange()
        self._scale = scale
        self.update()

    @property
    def scale(self) -> float:
        return self._scale

    def _path(self) -> QPainterPath:
        path = QPainterPath()
        if self.shape.kind == KIND_RECT:
            x, y, w, h = self.shape.bbox_xywh()
            path.addRect(QRectF(x, y, w, h))
        else:
            points = self.shape.points
            if len(points) < 2:
                return path
            polygon = QPolygonF([QPointF(float(p[0]), float(p[1])) for p in points])
            path.addPolygon(polygon)
            path.closeSubpath()
        return path

    def boundingRect(self) -> QRectF:
        margin = (HANDLE_PX + MARGIN_PX) / self._scale
        return self._path().boundingRect().adjusted(-margin, -margin, margin, margin)

    def shape(self) -> QPainterPath:
        path = self._path()
        stroker = QPainterPathStroker()
        stroker.setWidth(max(HIT_PX / self._scale, 1.0))
        outline = stroker.createStroke(path)
        return path.united(outline)

    # ---------------------------------------------------------------- gambar

    def paint(self, painter: QPainter, option, widget=None) -> None:  # noqa: ARG002
        if not self.shape.points:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = self._path()
        selected = self.isSelected()

        halo = QPen(QColor(0, 0, 0, 150))
        halo.setWidthF(4.2 if selected else 3.2)
        halo.setCosmetic(True)
        painter.setPen(halo)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        fill = QColor(self._color)
        fill.setAlpha(48 if selected else 34)
        pen = QPen(self._color)
        pen.setWidthF(2.0 if selected else 1.6)
        pen.setCosmetic(True)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawPath(path)

        if selected:
            self._paint_handles(painter)

    def _handles(self) -> list[QPointF]:
        if self.shape.kind == KIND_RECT:
            return [QPointF(float(x), float(y)) for x, y in self.shape.rect_corners()]
        return [QPointF(float(p[0]), float(p[1])) for p in self.shape.points]

    def _paint_handles(self, painter: QPainter) -> None:
        size = HANDLE_PX / self._scale
        border = QPen(QColor(0, 0, 0, 170))
        border.setWidthF(1.2)
        border.setCosmetic(True)
        painter.setPen(border)
        painter.setBrush(self._color)
        for point in self._handles():
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

    # --------------------------------------------------------------- interaksi

    def _handle_at(self, position: QPointF) -> int | None:
        if not self.isSelected():
            return None
        radius = (HANDLE_PX / 2 + 3.0) / self._scale
        nearest: int | None = None
        best = radius
        for index, point in enumerate(self._handles()):
            distance = ((point.x() - position.x()) ** 2 + (point.y() - position.y()) ** 2) ** 0.5
            if distance <= best:
                best = distance
                nearest = index
        return nearest

    def _clamp(self, x: float, y: float) -> tuple[float, float]:
        scene = self.scene()
        if scene is None:
            return x, y
        rect = scene.sceneRect()
        if rect.isEmpty():
            return x, y
        return (
            min(max(x, rect.left()), rect.right()),
            min(max(y, rect.top()), rect.bottom()),
        )

    def _set_handle(self, index: int, x: float, y: float) -> None:
        x, y = self._clamp(x, y)
        self.prepareGeometryChange()
        if self.shape.kind == KIND_RECT:
            x0, y0, x1, y1 = self.shape.bounds()
            if index == 0:
                x0, y0 = x, y
            elif index == 1:
                x1, y0 = x, y
            elif index == 2:
                x1, y1 = x, y
            else:
                x0, y1 = x, y
            self.shape.points = [
                [min(x0, x1), min(y0, y1)],
                [max(x0, x1), max(y0, y1)],
            ]
        else:
            points = self.shape.points
            if 0 <= index < len(points):
                points[index] = [x, y]
        self.update()

    def hoverMoveEvent(self, event) -> None:
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self.unsetCursor()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._handle_at(event.pos())
            if index is not None:
                self._drag_handle = index
                self.edit_started.emit()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_handle is not None:
            point = event.pos()
            self._set_handle(self._drag_handle, point.x(), point.y())
            event.accept()
            return
        super().mouseMoveEvent(event)
        if not self._moving and self.pos() != QPointF(0.0, 0.0):
            self._moving = True
            self.edit_started.emit()

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_handle is not None:
            self._drag_handle = None
            self.edit_finished.emit()
            event.accept()
            return

        super().mouseReleaseEvent(event)
        if self._moving:
            offset = self.pos()
            self._moving = False
            self.setPos(0.0, 0.0)
            self.shape.translated(offset.x(), offset.y())
            for point in self.shape.points:
                point[0], point[1] = self._clamp(point[0], point[1])
            self.prepareGeometryChange()
            self.update()
            self.edit_finished.emit()

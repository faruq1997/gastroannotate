"""Alat interaksi kanvas.

Setiap alat adalah mesin status kecil dengan antarmuka yang sama. Menambah
alat baru berarti menambah satu kelas, bukan menambah cabang di kanvas.
"""

from __future__ import annotations

from PySide6.QtCore import Qt

from ..core.annotation import KIND_POLYGON, KIND_RECT


class Tool:
    name = ""
    label = ""
    hint = ""
    cursor = Qt.CursorShape.CrossCursor

    def __init__(self, view) -> None:
        self.view = view

    def activate(self) -> None:
        self.view.cancel_draft()

    def deactivate(self) -> None:
        self.view.cancel_draft()

    def mouse_press(self, position, event) -> bool:  # noqa: ARG002
        return False

    def mouse_move(self, position, event) -> bool:  # noqa: ARG002
        return False

    def mouse_release(self, position, event) -> bool:  # noqa: ARG002
        return False

    def double_click(self, position, event) -> bool:  # noqa: ARG002
        return False

    def key_press(self, event) -> bool:  # noqa: ARG002
        return False


class SelectTool(Tool):
    name = "selekt"
    label = "Pilih"
    hint = (
        "Klik objek untuk memilih, tarik bagian dalam untuk memindah, "
        "tarik titik sudut untuk mengubah bentuk."
    )
    cursor = Qt.CursorShape.ArrowCursor

    def key_press(self, event) -> bool:
        if event.key() == Qt.Key.Key_Escape:
            self.view.cancel_draft()
            return False
        return False


class RectTool(Tool):
    name = "kotak"
    label = "Kotak"
    hint = "Tarik untuk membuat kotak, lepas tombol untuk selesai. Esc membatalkan."
    cursor = Qt.CursorShape.CrossCursor

    def activate(self) -> None:
        self.view.cancel_draft()

    def mouse_press(self, position, event) -> bool:
        if not self.view.has_image:
            return False
        self.view.begin_draft(KIND_RECT, position)
        return True

    def mouse_move(self, position, event) -> bool:
        if not self.view.draft_active:
            return False
        self.view.update_draft_cursor(position)
        return True

    def mouse_release(self, position, event) -> bool:
        if not self.view.draft_active:
            return False
        self.view.update_draft_cursor(position)
        self.view.finish_draft()
        return True

    def key_press(self, event) -> bool:
        if event.key() == Qt.Key.Key_Escape and self.view.draft_active:
            self.view.cancel_draft()
            return True
        return False


class PolygonTool(Tool):
    name = "poligon"
    label = "Poligon"
    hint = (
        "Klik untuk menambah titik. Klik titik pertama atau tekan Enter untuk menutup, "
        "Backspace menghapus titik terakhir, Esc membatalkan."
    )
    cursor = Qt.CursorShape.CrossCursor

    def mouse_press(self, position, event) -> bool:
        if not self.view.has_image:
            return False
        if not self.view.draft_active:
            self.view.begin_draft(KIND_POLYGON, position)
            return True
        if self.view.draft_point_count >= 3 and self.view.near_first_point(position):
            self.view.finish_draft()
            return True
        self.view.add_draft_point(position)
        return True

    def mouse_move(self, position, event) -> bool:
        if not self.view.draft_active:
            return False
        self.view.update_draft_cursor(position)
        return True

    def double_click(self, position, event) -> bool:
        if not self.view.draft_active:
            return False
        if self.view.draft_point_count >= 3:
            # Klik kedua dari klik ganda sudah menambah satu titik yang
            # menumpuk; buang dulu sebelum menutup.
            self.view.remove_last_draft_point()
            self.view.finish_draft()
        return True

    def key_press(self, event) -> bool:
        key = event.key()
        if key == Qt.Key.Key_Escape and self.view.draft_active:
            self.view.cancel_draft()
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.view.draft_active:
            if self.view.draft_point_count >= 3:
                self.view.finish_draft()
                return True
        if key == Qt.Key.Key_Backspace and self.view.draft_active:
            self.view.remove_last_draft_point()
            return True
        return False


TOOL_CLASSES = {
    SelectTool.name: SelectTool,
    RectTool.name: RectTool,
    PolygonTool.name: PolygonTool,
}


def create_tool(view, name: str) -> Tool:
    tool_class = TOOL_CLASSES.get(name, SelectTool)
    return tool_class(view)

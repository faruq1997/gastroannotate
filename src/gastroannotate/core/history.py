"""Riwayat urungkan (undo) berbasis cuplikan keadaan.

Untuk ratusan objek per gambar, menyalin daftar objek jauh lebih sederhana
dan cukup cepat dibandingkan menulis perintah per operasi.
"""

from __future__ import annotations

from .annotation import Shape


class History:
    def __init__(self, limit: int = 200) -> None:
        self._limit = max(int(limit), 1)
        self._undo: list[list[Shape]] = []
        self._redo: list[list[Shape]] = []

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def begin(self, shapes: list[Shape]) -> None:
        """Catat keadaan sebelum perubahan. Panggil sebelum objek diubah."""
        self._undo.append([shape.clone() for shape in shapes])
        if len(self._undo) > self._limit:
            del self._undo[0]
        self._redo.clear()

    def undo(self, current: list[Shape]) -> list[Shape] | None:
        if not self._undo:
            return None
        self._redo.append([shape.clone() for shape in current])
        return self._undo.pop()

    def redo(self, current: list[Shape]) -> list[Shape] | None:
        if not self._redo:
            return None
        self._undo.append([shape.clone() for shape in current])
        return self._redo.pop()

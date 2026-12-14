"""Rasterisasi objek menjadi mask biner.

Dipakai saat ekspor mask PNG: kotak dan poligon digambar langsung ke array
seukuran gambar asli, tanpa pustaka tambahan di luar OpenCV.
"""

from __future__ import annotations

import numpy as np


def polygon_to_mask(points: list[list[float]], height: int, width: int) -> np.ndarray:
    import cv2

    mask = np.zeros((int(height), int(width)), dtype=np.uint8)
    if len(points) >= 3:
        contour = np.array(points, dtype=np.int32).reshape(-1, 1, 2)
        cv2.fillPoly(mask, [contour], 1)
    return mask.astype(bool)


def rect_to_mask(points: list[list[float]], height: int, width: int) -> np.ndarray:
    import cv2

    mask = np.zeros((int(height), int(width)), dtype=np.uint8)
    if len(points) >= 2:
        (x0, y0), (x1, y1) = points[0], points[1]
        x_lo, x_hi = int(round(min(x0, x1))), int(round(max(x0, x1)))
        y_lo, y_hi = int(round(min(y0, y1))), int(round(max(y0, y1)))
        x_lo = max(x_lo, 0)
        y_lo = max(y_lo, 0)
        x_hi = min(x_hi, int(width))
        y_hi = min(y_hi, int(height))
        if x_hi > x_lo and y_hi > y_lo:
            cv2.rectangle(mask, (x_lo, y_lo), (x_hi - 1, y_hi - 1), 1, thickness=-1)
    return mask.astype(bool)

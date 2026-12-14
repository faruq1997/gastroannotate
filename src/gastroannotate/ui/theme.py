"""Tema tampilan.

Alasan pemilihan warna: aplikasi ini dipakai berjam-jam di depan citra
endoskopi yang didominasi merah dan merah muda. Aksen teal adalah lawan warna
yang tetap terbaca di atas jaringan, jadi aksen dipakai hanya untuk alat aktif
dan aksi utama. Tidak ada gradien, tidak ada bayangan dekoratif: setiap
permukaan punya satu tingkat elevasi saja.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    key: str
    label: str
    window: str
    surface: str
    surface_alt: str
    ink: str
    muted: str
    border: str
    accent: str
    accent_hover: str
    accent_ink: str
    accent_soft: str
    danger: str
    canvas: str


TERANG = Palette(
    key="terang",
    label="Terang",
    window="#EDF0EE",
    surface="#FFFFFF",
    surface_alt="#F3F6F4",
    ink="#16201D",
    muted="#54655F",
    border="#CBD4D0",
    accent="#0E6E5C",
    accent_hover="#0B5A4C",
    accent_ink="#FFFFFF",
    accent_soft="#DEEDE8",
    danger="#A8322A",
    canvas="#DBE0DD",
)

GELAP = Palette(
    key="gelap",
    label="Gelap",
    window="#14181A",
    surface="#1B2124",
    surface_alt="#222B2E",
    ink="#E9EDEA",
    muted="#A3B4AE",
    border="#303C3F",
    accent="#3FB59B",
    accent_hover="#57C6AD",
    accent_ink="#06110E",
    accent_soft="#1F3A35",
    danger="#E2715F",
    canvas="#0D1113",
)

PALETTES = {palette.key: palette for palette in (TERANG, GELAP)}
DEFAULT_KEY = "gelap"


def stylesheet(palette: Palette) -> str:
    p = palette
    return f"""
QWidget {{
    background: {p.window};
    color: {p.ink};
}}
QMainWindow, QDialog {{ background: {p.window}; }}
QLabel {{ background: transparent; color: {p.ink}; }}
QLabel[role="headline"] {{ font-size: 21px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {p.muted}; }}
QLabel[role="danger"] {{ color: {p.danger}; }}
QLabel[role="section"] {{ color: {p.muted}; font-size: 11px; font-weight: 600; }}
QLabel[role="value"] {{ font-weight: 600; }}

QFrame#panel {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 6px;
}}

QMenuBar {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
QMenuBar::item {{ padding: 5px 10px; background: transparent; }}
QMenuBar::item:selected {{ background: {p.accent_soft}; }}
QMenu {{ background: {p.surface}; border: 1px solid {p.border}; padding: 4px; }}
QMenu::item {{ padding: 6px 26px 6px 20px; border-radius: 4px; }}
QMenu::item:selected {{ background: {p.accent_soft}; }}
QMenu::item:disabled {{ color: {p.muted}; }}
QMenu::separator {{ height: 1px; background: {p.border}; margin: 5px 8px; }}

QToolBar {{
    background: {p.surface};
    border: none;
    border-bottom: 1px solid {p.border};
    padding: 5px 8px;
    spacing: 5px;
}}
QToolBar::separator {{ width: 1px; background: {p.border}; margin: 4px 7px; }}
QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 5px 11px;
    color: {p.ink};
}}
QToolButton:hover {{ background: {p.surface_alt}; }}
QToolButton:pressed {{ background: {p.border}; }}
QToolButton:checked {{ background: {p.accent}; color: {p.accent_ink}; }}
QToolButton:focus {{ border-color: {p.accent}; }}
QToolButton:disabled {{ color: {p.muted}; }}

QPushButton {{
    background: {p.surface};
    color: {p.ink};
    border: 2px solid {p.border};
    border-radius: 4px;
    padding: 6px 13px;
}}
QPushButton:hover {{ background: {p.surface_alt}; }}
QPushButton:pressed {{ background: {p.border}; }}
QPushButton:focus {{ border-color: {p.accent}; }}
QPushButton:disabled {{ color: {p.muted}; border-color: {p.border}; }}
QPushButton[role="primary"] {{
    background: {p.accent};
    color: {p.accent_ink};
    border-color: {p.accent};
}}
QPushButton[role="primary"]:hover {{ background: {p.accent_hover}; border-color: {p.accent_hover}; }}
QPushButton[role="primary"]:focus {{ border-color: {p.ink}; }}
QPushButton[role="danger"] {{ color: {p.danger}; }}
QPushButton[role="quiet"] {{ background: transparent; border-color: transparent; }}
QPushButton[role="quiet"]:hover {{ background: {p.surface_alt}; }}
QPushButton[role="quiet"]:focus {{ border-color: {p.accent}; }}

QListWidget {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 6px;
    padding: 2px;
    outline: none;
}}
QListWidget::item {{ padding: 6px 8px; border-radius: 4px; }}
QListWidget::item:hover {{ background: {p.surface_alt}; }}
QListWidget::item:selected {{ background: {p.accent}; color: {p.accent_ink}; }}
QListWidget:focus {{ border-color: {p.accent}; }}
QListWidget::item:selected:!active {{ background: {p.accent_soft}; color: {p.ink}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 4px;
    padding: 5px 8px;
    selection-background-color: {p.accent};
    selection-color: {p.accent_ink};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {p.accent}; }}
QComboBox QAbstractItemView {{
    background: {p.surface};
    border: 1px solid {p.border};
    selection-background-color: {p.accent};
    selection-color: {p.accent_ink};
}}

QCheckBox {{
    spacing: 8px;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 3px;
    padding: 2px;
}}
QCheckBox:focus {{ border-color: {p.accent}; color: {p.accent}; }}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {p.border};
    border-radius: 3px;
    background: {p.surface};
}}
QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
QCheckBox::indicator:checked {{
    background: {p.accent};
    border-color: {p.accent};
}}

QGroupBox {{
    border: 1px solid {p.border};
    border-radius: 6px;
    margin-top: 14px;
    padding: 10px 12px 12px 12px;
    background: {p.surface};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: {p.muted};
    font-weight: 600;
}}

QStatusBar {{ background: {p.surface}; border-top: 1px solid {p.border}; color: {p.muted}; }}
QStatusBar QLabel {{ color: {p.muted}; }}
QSplitter::handle {{ background: {p.border}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {p.border}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QToolTip {{
    background: {p.surface};
    color: {p.ink};
    border: 1px solid {p.border};
    padding: 4px 6px;
}}
"""

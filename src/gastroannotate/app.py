"""Titik masuk aplikasi GastroAnnotate."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from .brand import APP_NAME, APP_VERSION, ORG_NAME
from .ui.mainwindow import MainWindow


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    QApplication.setOrganizationName(ORG_NAME)
    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationVersion(APP_VERSION)

    app = QApplication(args)
    font = QFont()
    font.setPointSize(10)
    app.setFont(font)

    window = MainWindow()
    if len(args) > 1:
        folder = Path(args[1])
        if folder.is_dir():
            window.open_project_path(folder)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

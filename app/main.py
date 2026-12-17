"""Entry point for Opens Raid Loot."""

from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.gui.window import MainWindow
from app.paths import resource_root


def load_theme(app: QApplication) -> None:
    theme_path = resource_root() / "gui" / "theme.qss"
    if theme_path.is_file():
        app.setStyleSheet(theme_path.read_text(encoding="utf-8"))


def load_icon() -> QIcon:
    gui_dir = resource_root() / "gui"
    for name in ("icon.ico", "icon.png"):
        path = gui_dir / name
        if path.is_file():
            return QIcon(str(path))
    return QIcon()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Opens Raid Loot")
    app.setOrganizationName("Opens Raid Loot")
    load_theme(app)

    icon = load_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    window = MainWindow()
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

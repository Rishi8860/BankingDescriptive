from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from PySide6.QtGui import QFontDatabase

from rbi_descriptive_coach.config import APP_NAME
from rbi_descriptive_coach.ui.main_window import MainWindow


def _load_bundled_fonts() -> None:
    """Register bundled IBM Plex Sans weights so typography is consistent everywhere."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "rbi_descriptive_coach"
    if not (base / "assets" / "fonts").exists():
        base = Path(__file__).resolve().parent
    fonts_dir = base / "assets" / "fonts"
    if fonts_dir.exists():
        for ttf in fonts_dir.glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(ttf))


def _app_icon() -> "QIcon | None":
    """Load the application icon if a logo asset has been bundled."""
    from PySide6.QtGui import QIcon
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "rbi_descriptive_coach"
    for candidate in (base / "assets" / "icon.png", base / "assets" / "icon.ico",
                      Path(__file__).resolve().parent / "assets" / "icon.png"):
        if candidate.exists():
            return QIcon(str(candidate))
    return None


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = _app_icon()
    if icon is not None:
        app.setWindowIcon(icon)
    _load_bundled_fonts()
    # Design-system typography: IBM Plex Sans, falling back to platform sans fonts.
    font = app.font()
    font.setFamilies(["IBM Plex Sans", "Segoe UI", "Helvetica Neue", "Arial", "sans-serif"])
    font.setPointSize(10)
    app.setFont(font)
    app.setOrganizationName("RBI Descriptive Coach")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

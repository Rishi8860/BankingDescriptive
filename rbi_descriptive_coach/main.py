from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from rbi_descriptive_coach.config import APP_NAME
from rbi_descriptive_coach.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("RBI Descriptive Coach")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

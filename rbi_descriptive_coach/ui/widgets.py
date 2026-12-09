from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QPushButton, QWidget


class LoadingButton(QPushButton):
    """A QPushButton that disables itself and shows an animated label while busy.

    This makes button clicks idempotent: once a click starts an operation, the
    button is immediately disabled so further clicks are ignored by Qt until
    ``stop_loading`` is called, which prevents duplicate submissions/requests.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self._base_text = text
        self._loading_text = "Working"
        self._dots = 0
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._animate)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming convention
        super().setText(text)
        if not self._loading:
            self._base_text = text

    def is_loading(self) -> bool:
        return self._loading

    def start_loading(self, loading_text: str = "Working") -> None:
        self._loading_text = loading_text
        self._dots = 0
        super().setText(loading_text)
        if self._loading:
            return
        self._loading = True
        self.setDisabled(True)
        self._timer.start()

    def stop_loading(self, restore_text: str | None = None) -> None:
        self._timer.stop()
        self._loading = False
        self.setEnabled(True)
        super().setText(restore_text if restore_text is not None else self._base_text)

    def _animate(self) -> None:
        self._dots = (self._dots + 1) % 4
        super().setText(self._loading_text + "." * self._dots)


def apply_card_shadow(widget: QWidget, blur: int = 24, y_offset: int = 6, alpha: int = 35) -> None:
    """Attach a soft drop shadow to a card-like widget for a more polished look."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y_offset)
    effect.setColor(QColor(15, 23, 42, alpha))
    widget.setGraphicsEffect(effect)

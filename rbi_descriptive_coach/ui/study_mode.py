"""Fullscreen lockdown study-mode window.

While active, the window is frameless, always-on-top, and covers the whole screen.
Leaving early — via Escape, close attempts, or switching away from the window for
more than the grace period — cancels the test and consumes one of the user's three
daily study-mode strikes. Completing and submitting the test costs nothing.
"""
from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

FOCUS_GRACE_SECONDS = 10


class StudyModeWindow(QWidget):
    submitted = Signal(int, str, int)   # attempt_id, answer_text, elapsed_seconds
    cancelled = Signal()

    def __init__(self, question, attempt_id: int, minutes: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.question = question
        self.attempt_id = attempt_id
        self.total_seconds = max(1, minutes) * 60
        self._finished = False
        self.elapsed = QElapsedTimer()

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setWindowTitle("Study mode — locked test")
        self.setObjectName("studyModeWindow")

        root = QVBoxLayout(self)
        root.setContentsMargins(48, 36, 48, 32)
        root.setSpacing(16)

        header = QHBoxLayout()
        badge = QLabel("STUDY MODE — screen locked until you submit")
        badge.setObjectName("studyBadge")
        header.addWidget(badge)
        header.addStretch(1)
        self.grace_label = QLabel("")
        self.grace_label.setObjectName("studyGraceWarning")
        self.grace_label.setVisible(False)
        header.addWidget(self.grace_label)
        self.timer_label = QLabel()
        self.timer_label.setObjectName("studyTimer")
        header.addWidget(self.timer_label)
        root.addLayout(header)

        question_box = QTextEdit()
        question_box.setReadOnly(True)
        question_box.setObjectName("questionBox")
        question_box.setMaximumHeight(150)
        marks = getattr(question, "marks", "")
        question_box.setPlainText(f"[{marks} marks]  {question.question_text}")
        root.addWidget(question_box)

        self.editor = QTextEdit()
        self.editor.setPlaceholderText("Write your answer here. Do not leave this window — the test is cancelled if you exit early.")
        root.addWidget(self.editor, stretch=1)

        footer = QHBoxLayout()
        self.word_label = QLabel("0 words")
        self.word_label.setObjectName("muted")
        footer.addWidget(self.word_label)
        footer.addStretch(1)
        cancel_btn = QPushButton("Cancel test (uses 1 of 3 daily attempts)")
        cancel_btn.setObjectName("dangerButton")
        cancel_btn.clicked.connect(self.request_cancel)
        footer.addWidget(cancel_btn)
        submit_btn = QPushButton("Submit and finish test")
        submit_btn.setObjectName("primaryAction")
        submit_btn.clicked.connect(self._submit)
        footer.addWidget(submit_btn)
        root.addLayout(footer)

        self.tick = QTimer(self)
        self.tick.setInterval(1000)
        self.tick.timeout.connect(self._on_tick)
        self.elapsed.start()
        self.tick.start()
        self._update_timer_label()

        # Grace timer for focus loss: switching away too long cancels the test.
        self.grace_timer = QTimer(self)
        self.grace_timer.setSingleShot(True)
        self.grace_timer.setInterval(FOCUS_GRACE_SECONDS * 1000)
        self.grace_timer.timeout.connect(self._focus_violation)
        self._grace_deadline = 0

        self.editor.textChanged.connect(self._update_words)
        self.setStyleSheet("""
            QWidget#studyModeWindow { background: #F8FAFC; }
            QLabel#studyBadge {
                background: #0F172A; color: white; font-weight: 700;
                padding: 8px 14px; border-radius: 8px;
            }
            QLabel#studyTimer { font-size: 22px; font-weight: 700; color: #A16207; padding-right: 4px; }
            QLabel#studyGraceWarning {
                color: #B91C1C; font-weight: 700; padding-right: 12px;
            }
            QPushButton {
                background: #E8ECF1; color: #0F172A; border: none; border-radius: 8px;
                padding: 10px 16px; font-weight: 600;
            }
            QPushButton#primaryAction { background: #A16207; color: white; }
            QPushButton#primaryAction:hover { background: #854D06; }
            QPushButton#dangerButton { background: #FEE2E2; color: #B91C1C; }
            QPushButton#dangerButton:hover { background: #FECACA; }
            QTextEdit {
                background: white; border: 1px solid #CBD5E1; border-radius: 8px; padding: 10px;
            }
            QTextEdit#questionBox { background: #EFF6FF; border: 1px solid #BFDBFE; font-weight: 600; }
            QTextEdit:focus { border: 2px solid #0F172A; }
        """)

    # ---- lifecycle ----
    def start(self) -> None:
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.editor.setFocus()

    def finish(self) -> None:
        """Close the window legitimately (submit or confirmed cancel) without further prompts."""
        self._finished = True
        self.tick.stop()
        self.grace_timer.stop()
        self.close()

    # ---- timer ----
    def _on_tick(self) -> None:
        self._update_timer_label()
        if self.grace_timer.isActive():
            remaining = max(0, self.grace_timer.remainingTime() // 1000)
            self.grace_label.setText(f"Return to the test within {remaining}s or it is cancelled!")
        if self.remaining_seconds() <= 0:
            self._submit(force=True)

    def remaining_seconds(self) -> int:
        return self.total_seconds - int(self.elapsed.elapsed() / 1000)

    def _update_timer_label(self) -> None:
        remaining = max(0, self.remaining_seconds())
        self.timer_label.setText(f"{remaining // 60:02d}:{remaining % 60:02d}")

    def _update_words(self) -> None:
        self.word_label.setText(f"{len(self.editor.toPlainText().split())} words")

    # ---- submit / cancel ----
    def _submit(self, force: bool = False) -> None:
        if self._finished:
            return
        answer = self.editor.toPlainText().strip()
        if len(answer.split()) < 20 and not force:
            response = QMessageBox.question(
                self,
                "Short answer",
                "Your answer is shorter than 20 words. Submit it anyway?",
            )
            if response != QMessageBox.StandardButton.Yes:
                return
        elapsed_seconds = int(self.elapsed.elapsed() / 1000)
        self.finish()
        self.submitted.emit(self.attempt_id, answer, elapsed_seconds)

    def request_cancel(self) -> None:
        if self._finished:
            return
        response = QMessageBox.warning(
            self,
            "Cancel test?",
            "Cancelling now ends the test with no score and uses 1 of your 3 daily study-mode attempts.\n\nReally cancel?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response == QMessageBox.StandardButton.Yes:
            self.finish()
            self.cancelled.emit()

    def _focus_violation(self) -> None:
        if self._finished:
            return
        self.finish()
        self.cancelled.emit()

    # ---- lockdown behavior ----
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.request_cancel()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        if self._finished:
            event.accept()
            return
        # Alt+F4 / taskbar close attempts route through the cancellation flow.
        event.ignore()
        self.request_cancel()

    def event(self, event) -> bool:
        if self._finished:
            return super().event(event)
        if event.type() == QEvent.Type.WindowDeactivate:
            self.grace_label.setVisible(True)
            self.grace_timer.start()
        elif event.type() == QEvent.Type.WindowActivate:
            self.grace_timer.stop()
            self.grace_label.setVisible(False)
        return super().event(event)

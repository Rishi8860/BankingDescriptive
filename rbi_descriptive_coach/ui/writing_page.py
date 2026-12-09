from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QTextEdit, QVBoxLayout, QWidget

from rbi_descriptive_coach.models import GeneratedQuestion
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.widgets import LoadingButton, apply_card_shadow


class WritingPage(QWidget):
    submitted = Signal(int)

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.question: GeneratedQuestion | None = None
        self.question_id: int | None = None
        self.attempt_id: int | None = None
        self.timed = False
        self.remaining_seconds = 0
        self._submitting = False

        self.title = QLabel("Write your answer")
        self.title.setObjectName("pageTitle")
        self.meta = QLabel()
        self.meta.setObjectName("muted")

        self.question_box = QTextEdit()
        self.question_box.setReadOnly(True)
        self.question_box.setMaximumHeight(150)
        self.question_box.setObjectName("questionBox")

        self.timer_label = QLabel("—")
        self.timer_label.setObjectName("timerLabel")
        self.word_label = QLabel("0 words")
        self.word_label.setObjectName("muted")
        status_row = QHBoxLayout()
        status_row.addWidget(self.timer_label)
        status_row.addStretch(1)
        status_row.addWidget(self.word_label)

        self.editor = QTextEdit()
        self.editor.setPlaceholderText("Write a structured RBI-style answer here. Use an introduction, clear body paragraphs/headings, examples, and a conclusion.")
        self.editor.setAcceptRichText(False)

        self.save_state = QLabel("Draft autosaves locally.")
        self.save_state.setObjectName("muted")
        self.submit_button = LoadingButton("Submit for evaluation")
        self.submit_button.setObjectName("primaryAction")
        self.submit_button.setMinimumHeight(44)
        bottom = QHBoxLayout()
        bottom.addWidget(self.save_state)
        bottom.addStretch(1)
        bottom.addWidget(self.submit_button)

        frame = QFrame()
        frame.setObjectName("card")
        frame_layout = QVBoxLayout(frame)
        frame_layout.addWidget(self.meta)
        frame_layout.addWidget(self.question_box)
        apply_card_shadow(frame)

        layout = QVBoxLayout(self)
        layout.addWidget(self.title)
        layout.addWidget(frame)
        layout.addLayout(status_row)
        layout.addWidget(self.editor, stretch=1)
        layout.addLayout(bottom)

        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(1000)
        self.tick_timer.timeout.connect(self._tick)
        self.elapsed = QElapsedTimer()

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(1200)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.timeout.connect(self._autosave)

        self.editor.textChanged.connect(self._text_changed)
        self.submit_button.clicked.connect(self.submit)

    def load_attempt(self, question_id: int, question: GeneratedQuestion, attempt_id: int, timed: bool) -> None:
        self.question_id = question_id
        self.question = question
        self.attempt_id = attempt_id
        self.timed = timed
        self._submitting = False
        self.submit_button.stop_loading("Submit for evaluation")
        self.editor.blockSignals(True)
        self.editor.clear()
        self.editor.blockSignals(False)
        self.question_box.setPlainText(question.question)
        self.meta.setText(
            f"{question.exam} • {question.paper} • {question.topic} • {question.question_type} • {question.marks} marks • "
            f"Suggested: {question.suggested_word_range}, {question.suggested_time_minutes} min"
        )
        self.remaining_seconds = question.suggested_time_minutes * 60
        self.elapsed.start()
        self.tick_timer.start()
        if not timed:
            self.timer_label.setText("Untimed practice")
        self._update_word_count()
        self.save_state.setText("Draft autosaves locally.")
        self.editor.setFocus(Qt.FocusReason.OtherFocusReason)
        self._update_timer_label()

    @staticmethod
    def _format_seconds(seconds: int) -> str:
        minutes, secs = divmod(max(0, seconds), 60)
        return f"{minutes:02d}:{secs:02d}"

    def _update_timer_label(self) -> None:
        if self.timed:
            self.timer_label.setText(f"Time remaining {self._format_seconds(self.remaining_seconds)}")
        else:
            elapsed_seconds = int(self.elapsed.elapsed() / 1000) if self.elapsed.isValid() else 0
            self.timer_label.setText(f"Elapsed {self._format_seconds(elapsed_seconds)}")

    def _tick(self) -> None:
        if not self.timed:
            self._update_timer_label()
            return
        self.remaining_seconds -= 1
        self._update_timer_label()
        if self.remaining_seconds <= 0:
            self.tick_timer.stop()
            answer_words = len(self.editor.toPlainText().split())
            if answer_words >= 20 and not self._submitting:
                QMessageBox.information(self, "Time is up", "Time is over. Your answer will now be submitted.")
                self.submit(force=True)
            else:
                QMessageBox.information(self, "Time is up", "Time is over. You can still submit manually, but the overtime will be recorded.")

    def _text_changed(self) -> None:
        self._update_word_count()
        self.autosave_timer.start()

    def _update_word_count(self) -> None:
        count = len(self.editor.toPlainText().split())
        self.word_label.setText(f"{count} words")

    def _autosave(self) -> None:
        if self.attempt_id is None or self._submitting:
            return
        self.repo.update_attempt_text(self.attempt_id, self.editor.toPlainText())
        self.save_state.setText("Draft saved.")

    def flush_draft(self) -> None:
        if self.attempt_id is not None and not self._submitting:
            self.repo.update_attempt_text(self.attempt_id, self.editor.toPlainText())

    def submit(self, force: bool = False) -> None:
        if self.attempt_id is None or self._submitting:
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
        self._submitting = True
        self.tick_timer.stop()
        self.autosave_timer.stop()
        elapsed_seconds = int(self.elapsed.elapsed() / 1000) if self.elapsed.isValid() else None
        self.repo.submit_attempt(self.attempt_id, answer, elapsed_seconds)
        self.submit_button.start_loading("Submitting")
        self.submitted.emit(self.attempt_id)

    def reset_submit_state(self) -> None:
        self._submitting = False
        self.submit_button.stop_loading("Submit for evaluation")

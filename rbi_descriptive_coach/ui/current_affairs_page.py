from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.widgets import LoadingButton, apply_card_shadow


class CurrentAffairsPage(QWidget):
    upload_requested = Signal(str, str)  # month_label, pdf_path

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.selected_pdf_path = ""
        self.quiz_questions: list[dict[str, Any]] = []
        self.quiz_index = 0
        self.attempt_id: int | None = None
        self.current_score = 0
        self._answer_buttons: list[QRadioButton] = []
        self._source_pdf_path: str | None = None
        self._source_pdf_page: int | None = None

        self.title = QLabel("Current Affairs MCQ Test")
        self.title.setObjectName("pageTitle")
        self.subtitle = QLabel(
            "Upload a monthly current-affairs PDF once. Gemini extracts exam-oriented MCQs with source excerpts, "
            "then you can practice randomized quizzes and track monthly preparation."
        )
        self.subtitle.setObjectName("muted")
        self.subtitle.setWordWrap(True)

        # Upload card
        upload_card = QFrame()
        upload_card.setObjectName("card")
        upload_layout = QVBoxLayout(upload_card)
        upload_title = QLabel("1. Upload monthly current-affairs PDF")
        upload_title.setObjectName("sectionTitle")
        upload_layout.addWidget(upload_title)

        upload_row = QHBoxLayout()
        upload_row.addWidget(QLabel("Month"))
        self.month_input = QLineEdit(self._default_month_label())
        self.month_input.setMaximumWidth(180)
        upload_row.addWidget(self.month_input)
        self.file_button = QPushButton("Choose PDF…")
        self.file_button.clicked.connect(self.choose_pdf)
        upload_row.addWidget(self.file_button)
        self.file_label = QLabel("No PDF selected")
        self.file_label.setObjectName("muted")
        upload_row.addWidget(self.file_label, stretch=1)
        self.upload_button = LoadingButton("Generate MCQs from PDF")
        self.upload_button.setObjectName("primaryAction")
        self.upload_button.clicked.connect(self._emit_upload)
        upload_row.addWidget(self.upload_button)
        upload_layout.addLayout(upload_row)
        self.upload_status = QLabel("Use a text-based PDF. Scanned image-only PDFs cannot be read.")
        self.upload_status.setObjectName("muted")
        self.upload_status.setWordWrap(True)
        upload_layout.addWidget(self.upload_status)
        self.generation_progress = QProgressBar()
        self.generation_progress.setVisible(False)
        self.generation_progress.setMinimumHeight(14)
        self.generation_progress.setTextVisible(True)
        upload_layout.addWidget(self.generation_progress)
        apply_card_shadow(upload_card)

        # Question bank + controls card
        bank_card = QFrame()
        bank_card.setObjectName("card")
        bank_layout = QVBoxLayout(bank_card)
        bank_header = QHBoxLayout()
        bank_title = QLabel("2. Current-affairs question bank")
        bank_title.setObjectName("sectionTitle")
        bank_header.addWidget(bank_title)
        bank_header.addStretch(1)
        self.total_label = QLabel("0 questions")
        self.total_label.setObjectName("statValue")
        bank_header.addWidget(self.total_label)
        bank_layout.addLayout(bank_header)

        self.documents_table = QTableWidget(0, 4)
        self.documents_table.setHorizontalHeaderLabels(["Month", "PDF", "Questions", "Uploaded"])
        self.documents_table.horizontalHeader().setStretchLastSection(True)
        self.documents_table.setMaximumHeight(155)
        self.documents_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.documents_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.documents_table.doubleClicked.connect(self.open_selected_document_pdf)
        bank_layout.addWidget(self.documents_table)
        hint = QLabel("Double-click a row to open the archived source PDF. Every MCQ keeps its source file, page, and excerpt for verification.")
        hint.setObjectName("muted")
        bank_layout.addWidget(hint)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Practice from"))
        self.document_combo = QComboBox()
        self.document_combo.setMinimumWidth(250)
        controls.addWidget(self.document_combo)
        controls.addWidget(QLabel("Questions"))
        self.quiz_size_spin = QSpinBox()
        self.quiz_size_spin.setRange(5, 50)
        self.quiz_size_spin.setValue(10)
        controls.addWidget(self.quiz_size_spin)
        controls.addStretch(1)
        self.start_button = LoadingButton("Start random MCQ test")
        self.start_button.setObjectName("primaryAction")
        self.start_button.clicked.connect(self.start_quiz)
        controls.addWidget(self.start_button)
        bank_layout.addLayout(controls)
        apply_card_shadow(bank_card)

        # Quiz card
        self.quiz_card = QFrame()
        self.quiz_card.setObjectName("card")
        quiz_layout = QVBoxLayout(self.quiz_card)
        quiz_top = QHBoxLayout()
        self.quiz_title = QLabel("3. Practice test")
        self.quiz_title.setObjectName("sectionTitle")
        quiz_top.addWidget(self.quiz_title)
        quiz_top.addStretch(1)
        self.quiz_progress_label = QLabel("Start a test when ready")
        self.quiz_progress_label.setObjectName("muted")
        quiz_top.addWidget(self.quiz_progress_label)
        quiz_layout.addLayout(quiz_top)

        self.question_label = QTextBrowser()
        self.question_label.setMaximumHeight(115)
        self.question_label.setPlaceholderText("Questions will appear here after you start a random MCQ test.")
        quiz_layout.addWidget(self.question_label)

        self.option_group = QButtonGroup(self)
        self.options_frame = QFrame()
        options_layout = QVBoxLayout(self.options_frame)
        options_layout.setContentsMargins(8, 4, 8, 4)
        for index, letter in enumerate("ABCD"):
            button = QRadioButton(f"{letter}.")
            button.setStyleSheet("padding: 8px; font-size: 14px;")
            self.option_group.addButton(button, index)
            options_layout.addWidget(button)
            self._answer_buttons.append(button)
        quiz_layout.addWidget(self.options_frame)

        action_row = QHBoxLayout()
        self.answer_button = QPushButton("Submit answer")
        self.answer_button.setObjectName("primaryAction")
        self.answer_button.clicked.connect(self.submit_answer)
        self.answer_button.setEnabled(False)
        action_row.addWidget(self.answer_button)
        self.next_button = QPushButton("Next question")
        self.next_button.setObjectName("secondaryAction")
        self.next_button.clicked.connect(self.next_question)
        self.next_button.setEnabled(False)
        action_row.addWidget(self.next_button)
        self.open_pdf_button = QPushButton("Open source PDF")
        self.open_pdf_button.setObjectName("secondaryAction")
        self.open_pdf_button.clicked.connect(self.open_source_pdf)
        self.open_pdf_button.setEnabled(False)
        action_row.addWidget(self.open_pdf_button)
        action_row.addStretch(1)
        self.live_score_label = QLabel("")
        self.live_score_label.setObjectName("timerLabel")
        action_row.addWidget(self.live_score_label)
        quiz_layout.addLayout(action_row)

        self.feedback_box = QTextEdit()
        self.feedback_box.setReadOnly(True)
        self.feedback_box.setMaximumHeight(175)
        self.feedback_box.setPlaceholderText("After answering, the correct answer, explanation, and source excerpt will appear here.")
        quiz_layout.addWidget(self.feedback_box)
        apply_card_shadow(self.quiz_card)

        # Progress card
        progress_card = QFrame()
        progress_card.setObjectName("card")
        progress_layout = QVBoxLayout(progress_card)
        progress_header = QHBoxLayout()
        progress_title = QLabel("Preparation progress")
        progress_title.setObjectName("sectionTitle")
        progress_header.addWidget(progress_title)
        progress_header.addStretch(1)
        self.progress_summary = QLabel("No attempts yet")
        self.progress_summary.setObjectName("muted")
        progress_header.addWidget(self.progress_summary)
        progress_layout.addLayout(progress_header)

        self.attempts_table = QTableWidget(0, 5)
        self.attempts_table.setHorizontalHeaderLabels(["Date", "Month", "Score", "Correct", "Accuracy"])
        self.attempts_table.horizontalHeader().setStretchLastSection(True)
        self.attempts_table.setMaximumHeight(145)
        self.attempts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        progress_layout.addWidget(self.attempts_table)
        self.weak_topics_label = QLabel("Weak topics will appear after a few tests.")
        self.weak_topics_label.setObjectName("muted")
        self.weak_topics_label.setWordWrap(True)
        progress_layout.addWidget(self.weak_topics_label)

        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        layout.addWidget(upload_card)
        layout.addWidget(bank_card)
        layout.addWidget(self.quiz_card)
        layout.addWidget(progress_card)
        layout.addStretch(1)
        self.refresh()

    @staticmethod
    def _default_month_label() -> str:
        today = date.today()
        year = today.year if today.month > 1 else today.year - 1
        month = today.month - 1 if today.month > 1 else 12
        return date(year, month, 1).strftime("%B %Y")

    def choose_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose current-affairs PDF", "", "PDF files (*.pdf)")
        if path:
            self.selected_pdf_path = path
            self.file_label.setText(Path(path).name)

    def _emit_upload(self) -> None:
        month = self.month_input.text().strip()
        if not month:
            QMessageBox.information(self, "Month required", "Enter the current-affairs month, for example December 2025.")
            return
        if not self.selected_pdf_path:
            QMessageBox.information(self, "PDF required", "Choose the monthly current-affairs PDF first.")
            return
        self.upload_requested.emit(month, self.selected_pdf_path)

    def set_upload_busy(self, busy: bool, message: str = "") -> None:
        if busy:
            self.upload_button.start_loading("Generating MCQs")
        else:
            self.upload_button.stop_loading("Generate MCQs from PDF")
            self.generation_progress.setVisible(False)
        if message:
            self.upload_status.setText(message)

    def set_generation_progress(self, done_chunks: int, total_chunks: int, questions_so_far: int) -> None:
        """Update the live chunk-by-chunk generation progress display."""
        self.generation_progress.setVisible(True)
        self.generation_progress.setMaximum(max(1, total_chunks))
        self.generation_progress.setValue(done_chunks)
        self.generation_progress.setFormat(f"Chunk {done_chunks}/{total_chunks} • {questions_so_far} MCQs so far")

    def refresh(self) -> None:
        documents = self.repo.list_ca_documents()
        self._refresh_documents(documents)
        self._refresh_progress()

    def _refresh_documents(self, documents: list[dict[str, Any]]) -> None:
        self.documents_table.setRowCount(len(documents))
        current_document = self.document_combo.currentData()
        self.document_combo.blockSignals(True)
        self.document_combo.clear()
        self.document_combo.addItem("All uploaded months", None)
        total = 0
        selected_index = 0
        for row_index, doc in enumerate(documents):
            total += int(doc.get("question_count") or 0)
            values = [
                str(doc.get("month_label") or ""),
                str(doc.get("file_name") or ""),
                str(doc.get("question_count") or 0),
                str(doc.get("created_at") or "")[:10],
            ]
            for column, value in enumerate(values):
                self.documents_table.setItem(row_index, column, QTableWidgetItem(value))
            label = f"{doc['month_label']} ({doc.get('question_count') or 0} questions)"
            self.document_combo.addItem(label, int(doc["id"]))
            if current_document == int(doc["id"]):
                selected_index = row_index + 1
        self.document_combo.setCurrentIndex(selected_index)
        self.document_combo.blockSignals(False)
        self.total_label.setText(f"{total} questions")

    def _refresh_progress(self) -> None:
        stats = self.repo.mcq_progress_stats()
        avg = stats["average_score"]
        self.progress_summary.setText(
            f"{stats['completed_quizzes']} quizzes • {stats['total_answers']} answers • "
            + (f"average {avg}%" if avg is not None else "no completed quiz yet")
        )
        attempts = self.repo.list_mcq_attempts()
        self.attempts_table.setRowCount(len(attempts))
        for row_index, attempt in enumerate(attempts):
            correct = int(attempt.get("correct_count") or 0)
            size = int(attempt.get("quiz_size") or 0)
            values = [
                str(attempt.get("completed_at") or "")[:10],
                str(attempt.get("month_label") or "All months"),
                f"{correct}/{size}",
                str(correct),
                f"{attempt.get('score_percent') or 0}%",
            ]
            for column, value in enumerate(values):
                self.attempts_table.setItem(row_index, column, QTableWidgetItem(value))
        weak = stats.get("weak_topics", [])
        if weak:
            text = "Weakest topics: " + "; ".join(
                f"{row['topic']} ({round(row['accuracy'] or 0)}% over {row['answers']} answers)" for row in weak[:4]
            )
            self.weak_topics_label.setText(text)

    def _selected_document_id(self) -> int | None:
        value = self.document_combo.currentData()
        return int(value) if value is not None else None

    def start_quiz(self) -> None:
        document_id = self._selected_document_id()
        size = self.quiz_size_spin.value()
        questions = self.repo.get_random_mcq_questions(document_id, size)
        if not questions:
            QMessageBox.information(self, "No questions", "Upload a current-affairs PDF and generate MCQs first.")
            return
        self.quiz_questions = questions
        self.quiz_index = 0
        self.current_score = 0
        self.attempt_id = self.repo.create_mcq_attempt(document_id, len(questions))
        self.start_button.start_loading("Test running")
        self._show_question()
        self.live_score_label.setText(f"Score: 0/{len(questions)}")

    def _current_question(self) -> dict[str, Any] | None:
        if 0 <= self.quiz_index < len(self.quiz_questions):
            return self.quiz_questions[self.quiz_index]
        return None

    def _show_question(self) -> None:
        question = self._current_question()
        if question is None:
            return
        self.quiz_progress_label.setText(f"Question {self.quiz_index + 1} of {len(self.quiz_questions)}")
        self.question_label.setHtml(
            f"<div style='padding:8px'><b>{question['question_text']}</b><br>"
            f"<span style='color:#64748b'>{question['topic']} • {question['difficulty']}</span></div>"
        )
        options = [question["option_a"], question["option_b"], question["option_c"], question["option_d"]]
        for button, letter, option in zip(self._answer_buttons, "ABCD", options):
            button.setText(f"{letter}.  {option}")
            button.setEnabled(True)
            button.setAutoExclusive(False)
            button.setChecked(False)
            button.setAutoExclusive(True)
            button.setStyleSheet("padding: 8px; font-size: 14px; color: #0f172a;")
        self.feedback_box.clear()
        self.answer_button.setEnabled(True)
        self.next_button.setEnabled(False)
        self.open_pdf_button.setEnabled(False)

    def submit_answer(self) -> None:
        question = self._current_question()
        if question is None or self.attempt_id is None:
            return
        selected_id = self.option_group.checkedId()
        if selected_id < 0:
            QMessageBox.information(self, "Choose an option", "Select one option before submitting.")
            return
        selected = "ABCD"[selected_id]
        correct = str(question["correct_option"])
        is_correct = self.repo.save_mcq_answer(self.attempt_id, int(question["id"]), selected, correct)
        if is_correct:
            self.current_score += 1
        correct_index = "ABCD".index(correct)
        for index, button in enumerate(self._answer_buttons):
            button.setEnabled(False)
            if index == correct_index:
                button.setStyleSheet("padding: 8px; font-size: 14px; color: #166534; font-weight: 700; background: #dcfce7; border-radius: 7px;")
            elif index == selected_id:
                button.setStyleSheet("padding: 8px; font-size: 14px; color: #991b1b; font-weight: 700; background: #fee2e2; border-radius: 7px;")
        correct_option_text = [question["option_a"], question["option_b"], question["option_c"], question["option_d"]][correct_index]
        verdict = "Correct" if is_correct else "Incorrect"
        color = "#166534" if is_correct else "#991b1b"
        page = f"Page {question['source_page']}" if question.get("source_page") else "Page not recorded"
        document = self.repo.get_ca_document(int(question["document_id"])) if question.get("document_id") else None
        file_name = (document or {}).get("file_name") or "source PDF"
        stored_path = (document or {}).get("stored_file_path")
        self._source_pdf_path = stored_path if stored_path else None
        self._source_pdf_page = int(question["source_page"]) if question.get("source_page") else None
        self.open_pdf_button.setEnabled(bool(self._source_pdf_path))
        self.feedback_box.setHtml(
            f"<div style='padding:10px;line-height:150%'>"
            f"<p><b style='color:{color}'>{verdict}.</b> Correct answer: <b>{correct}. {correct_option_text}</b></p>"
            f"<p><b>Explanation:</b> {question.get('explanation') or 'Verify using the source excerpt below.'}</p>"
            f"<p><b>Source:</b> {file_name}, {page}<br><i>{question['source_excerpt']}</i></p>"
            f"</div>"
        )
        self.live_score_label.setText(f"Score: {self.current_score}/{len(self.quiz_questions)}")
        self.answer_button.setEnabled(False)
        self.next_button.setEnabled(True)
        if self.quiz_index == len(self.quiz_questions) - 1:
            self.next_button.setText("Finish test")
        else:
            self.next_button.setText("Next question")

    def next_question(self) -> None:
        if self.quiz_index < len(self.quiz_questions) - 1:
            self.quiz_index += 1
            self._show_question()
            return
        self.finish_quiz()

    def finish_quiz(self) -> None:
        if self.attempt_id is None:
            return
        result = self.repo.complete_mcq_attempt(self.attempt_id)
        self.start_button.stop_loading("Start random MCQ test")
        self.answer_button.setEnabled(False)
        self.next_button.setEnabled(False)
        self.quiz_progress_label.setText("Test completed")
        if result:
            score = result.get("score_percent") or 0
            self.feedback_box.setHtml(
                f"<div style='padding:10px'><h3>Test complete</h3>"
                f"<p>Score: <b>{result['correct_count']}/{result['quiz_size']} ({score}%)</b></p>"
                f"<p>Your result has been saved in the local preparation log.</p></div>"
            )
        self.attempt_id = None
        self.refresh()

    def open_source_pdf(self) -> None:
        """Open the archived PDF for the current question, best-effort at its source page."""
        if not self._source_pdf_path:
            return
        url = QUrl.fromLocalFile(self._source_pdf_path)
        if self._source_pdf_page:
            url = QUrl(url.toString() + f"#page={self._source_pdf_page}")
        QDesktopServices.openUrl(url)

    def open_selected_document_pdf(self) -> None:
        """Open the archived PDF for the double-clicked document row."""
        row = self.documents_table.currentRow()
        documents = self.repo.list_ca_documents()
        if not (0 <= row < len(documents)):
            return
        path = documents[row].get("stored_file_path")
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.information(self, "PDF not archived", "This document was imported before PDF archiving was added.")

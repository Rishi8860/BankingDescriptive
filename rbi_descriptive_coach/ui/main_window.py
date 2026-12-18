from __future__ import annotations

import random
from collections.abc import Callable
from datetime import date
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from rbi_descriptive_coach.agents.workflows import GeminiCoachService
from rbi_descriptive_coach.config import (
    APP_NAME,
    DEFAULT_MODEL,
    DIFFICULTIES,
    random_topic_and_type,
    task_profile,
)
from rbi_descriptive_coach.models import EvaluationContext, QuestionRequest
from rbi_descriptive_coach.services.keyring_service import ApiKeyStore
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.current_affairs_page import CurrentAffairsPage
from rbi_descriptive_coach.ui.dashboard_page import DashboardPage
from rbi_descriptive_coach.ui.practice_page import PracticePage
from rbi_descriptive_coach.ui.progress_page import ProgressPage
from rbi_descriptive_coach.ui.question_bank_page import QuestionBankPage
from rbi_descriptive_coach.ui.results_page import ResultsPage
from rbi_descriptive_coach.ui.settings_page import SettingsPage
from rbi_descriptive_coach.ui.workers import WorkerThread
from rbi_descriptive_coach.ui.writing_page import WritingPage


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 820)
        self.repo = Repository()
        self.key_store = ApiKeyStore()
        self.workers: list[WorkerThread] = []

        self.dashboard = DashboardPage(self.repo)
        self.practice = PracticePage(self.repo)
        self.writing = WritingPage(self.repo)
        self.results = ResultsPage(self.repo)
        self.progress = ProgressPage(self.repo)
        self.question_bank = QuestionBankPage(self.repo)
        self.current_affairs = CurrentAffairsPage(self.repo)
        self.settings = SettingsPage(self.repo, self.key_store)

        self.stack = QStackedWidget()
        # Fixed-content pages are wrapped in scroll areas so nothing can be cut
        # off out of frame at small window sizes. Writing/results manage their
        # own space with stretchy editors and internal scrolling, so they are
        # stacked directly to preserve their expanding layouts.
        scroll_wrapped = {"dashboard", "practice", "progress", "question_bank", "current_affairs", "settings"}
        self.page_indexes = {}
        for key, page in [
            ("dashboard", self.dashboard),
            ("practice", self.practice),
            ("writing", self.writing),
            ("results", self.results),
            ("progress", self.progress),
            ("question_bank", self.question_bank),
            ("current_affairs", self.current_affairs),
            ("settings", self.settings),
        ]:
            widget = self._scrolled_page(page) if key in scroll_wrapped else page
            self.page_indexes[key] = self.stack.addWidget(widget)

        self.nav = QListWidget()
        self.nav.setObjectName("navList")
        self.nav.setFixedWidth(210)
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nav_items = [
            ("📊   Dashboard", "dashboard"),
            ("✍️   Custom practice", "practice"),
            ("📝   Answer editor", "writing"),
            ("📚   Question bank", "question_bank"),
            ("🗞️   Current affairs", "current_affairs"),
            ("📈   Progress log", "progress"),
            ("⚙️   Settings", "settings"),
        ]
        for label, key in self.nav_items:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.nav.addItem(item)
        self.nav.setCurrentRow(0)

        nav_container = QWidget()
        nav_container.setObjectName("navContainer")
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(0)
        brand = QLabel("RBI & IBPS\nDescriptive Coach")
        brand.setObjectName("brandLabel")
        nav_layout.addWidget(brand)
        nav_layout.addWidget(self.nav, stretch=1)

        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(nav_container)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(26, 22, 26, 22)
        content_layout.addWidget(self.stack)
        layout.addWidget(content, stretch=1)
        self.setCentralWidget(container)

        self._connect_signals()
        self._apply_stylesheet()
        self.statusBar().showMessage("Ready")
        if not self.key_store.exists():
            self.dashboard.notice.setText("No Gemini API key is saved yet. Open Settings and add your key before generating or evaluating answers.")

    @staticmethod
    def _scrolled_page(page: QWidget) -> QScrollArea:
        """Wrap a page in a scroll area so its content can never overflow out of frame."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setObjectName("pageScroll")
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(page)
        return scroll

    def _connect_signals(self) -> None:
        self.nav.currentRowChanged.connect(self._nav_changed)
        self.dashboard.daily_paper_requested.connect(self.start_daily_for_paper)
        self.dashboard.custom_practice_requested.connect(lambda: self.show_page("practice"))
        self.dashboard.progress_requested.connect(lambda: self.show_page("progress"))
        self.dashboard.settings_requested.connect(lambda: self.show_page("settings"))
        self.practice.generation_requested.connect(self.generate_question)
        self.writing.submitted.connect(self.evaluate_attempt)
        self.progress.open_attempt_requested.connect(self.open_existing_evaluation)
        self.question_bank.practice_requested.connect(self.open_question_for_practice)
        self.current_affairs.upload_requested.connect(self.process_current_affairs_pdf)
        self.settings.test_requested.connect(self.test_gemini_key)
        self.settings.settings_saved.connect(self._settings_saved)

    def _apply_stylesheet(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background: #f1f5f9;
                color: #0f172a;
                font-family: 'Segoe UI', Arial;
                font-size: 14px;
            }

            /* Sidebar */
            QWidget#navContainer { background: #0b1324; }
            QLabel#brandLabel {
                color: white; font-size: 16px; font-weight: 700;
                padding: 26px 18px 18px 18px; border-bottom: 1px solid #1e293b;
            }
            QListWidget#navList {
                background: #0b1324; color: #cbd5e1; border: none; padding: 14px 10px; font-size: 14px;
                outline: none;
            }
            QListWidget#navList::item { padding: 12px 12px; border-radius: 8px; margin: 3px 0; }
            QListWidget#navList::item:hover { background: #172036; color: white; }
            QListWidget#navList::item:selected { background: #2563eb; color: white; font-weight: 600; }

            /* Typography */
            QLabel#pageTitle { font-size: 25px; font-weight: 700; color: #0f172a; }
            QLabel#sectionTitle { font-size: 16px; font-weight: 700; color: #1e293b; }
            QLabel#muted { color: #64748b; }
            QLabel#statValue { font-size: 23px; font-weight: 700; color: #1d4ed8; }
            QLabel#timerLabel { font-size: 16px; font-weight: 700; color: #b45309; }
            QLabel#noticeLabel {
                color: #92400e; background: #fffbeb; border: 1px solid #fde68a;
                border-radius: 8px; padding: 10px 12px;
            }

            /* Cards */
            QFrame#card, QLabel#card {
                background: white; border: 1px solid #e5e9f0; border-radius: 14px; padding: 16px;
            }
            QFrame#dailyRow {
                background: #f8fafc; border: 1px solid #e5e9f0; border-radius: 10px;
            }
            QFrame#dailyRow:hover { border: 1px solid #c7d2e3; }
            QLabel#dailyRowTitle { font-weight: 650; color: #0f172a; }

            /* Inputs */
            QTextEdit, QTextBrowser, QLineEdit, QComboBox, QSpinBox, QTableWidget, QListWidget {
                background: white; border: 1px solid #d6dce5; border-radius: 9px; padding: 8px;
                selection-background-color: #bfdbfe;
            }
            QComboBox::drop-down { border: none; width: 22px; }
            QTextEdit:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1px solid #2563eb;
            }
            QTextEdit#questionBox { background: #eff6ff; border: 1px solid #bfdbfe; font-weight: 600; }
            QTextEdit#answerReview { line-height: 160%; font-size: 15px; padding: 14px; }
            QListWidget::item { border-radius: 10px; margin: 5px 2px; padding: 0px; }
            QListWidget::item:selected { background: transparent; border: 2px solid #2563eb; }

            /* Buttons */
            QPushButton {
                background: #e2e8f0; color: #0f172a; border: none; border-radius: 9px;
                padding: 10px 16px; font-weight: 600;
            }
            QPushButton:hover { background: #cbd5e1; }
            QPushButton:disabled { background: #eef2f7; color: #9aa6b6; }
            QPushButton#primaryAction { background: #2563eb; color: white; }
            QPushButton#primaryAction:hover { background: #1d4ed8; }
            QPushButton#primaryAction:disabled { background: #93b4f1; color: #eef3fe; }
            QPushButton#secondaryAction { background: #e5e9f0; color: #1e293b; }
            QPushButton#secondaryAction:hover { background: #d8dee8; }
            QPushButton#dangerButton { background: #fee2e2; color: #b91c1c; }
            QPushButton#dangerButton:hover { background: #fecaca; }

            /* Tabs & tables */
            QScrollArea#pageScroll { background: transparent; border: none; }
            QScrollArea#pageScroll > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
            QScrollBar::handle:vertical { background: #c3ccd9; border-radius: 5px; min-height: 28px; }
            QScrollBar::handle:vertical:hover { background: #9aa8bd; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
            QScrollBar::handle:horizontal { background: #c3ccd9; border-radius: 5px; min-width: 28px; }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
            QTabWidget::pane { border: 1px solid #e5e9f0; border-radius: 10px; background: white; top: -1px; }
            QTabBar::tab {
                padding: 9px 16px; margin-right: 4px; background: #e5e9f0; color: #475569;
                border-top-left-radius: 9px; border-top-right-radius: 9px; font-weight: 600;
            }
            QTabBar::tab:selected { background: white; color: #1d4ed8; }
            QHeaderView::section {
                background: #f8fafc; border: none; border-bottom: 1px solid #e5e9f0; padding: 9px; font-weight: 650;
            }
            QTableWidget { gridline-color: #eef2f7; }
            QTableWidget::item:selected { background: #dbeafe; color: #0f172a; }

            /* Status bar */
            QStatusBar { background: #0b1324; color: #cbd5e1; }
            """
        )

    def show_page(self, key: str) -> None:
        self.stack.setCurrentIndex(self.page_indexes[key])
        for row, (_, nav_key) in enumerate(self.nav_items):
            if nav_key == key:
                self.nav.blockSignals(True)
                self.nav.setCurrentRow(row)
                self.nav.blockSignals(False)
                break
        if key == "dashboard":
            self.dashboard.refresh()
        elif key == "progress":
            self.progress.refresh()
        elif key == "question_bank":
            self.question_bank.refresh()
        elif key == "current_affairs":
            self.current_affairs.refresh()

    def _nav_changed(self, row: int) -> None:
        if 0 <= row < len(self.nav_items):
            self.show_page(self.nav_items[row][1])

    def _settings_saved(self) -> None:
        self.dashboard.notice.setText("")
        self.statusBar().showMessage("Settings saved", 4000)

    def _api_key(self) -> str | None:
        key = self.key_store.get()
        if not key:
            QMessageBox.information(self, "Gemini key required", "Add your Gemini API key in Settings before using AI generation or evaluation.")
            self.show_page("settings")
            return None
        return key

    def _model(self) -> str:
        return self.repo.get_setting("gemini_model", DEFAULT_MODEL) or DEFAULT_MODEL

    def _strictness(self) -> str:
        return self.repo.get_setting("strictness", "Strict RBI examiner") or "Strict RBI examiner"

    def _run_worker(self, fn: Callable[[], Any], on_success: Callable[[Any], None], on_error: Callable[[str], None] | None = None) -> None:
        worker = WorkerThread(fn, self)
        self.workers.append(worker)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_error or (lambda error: self._show_error("Operation failed", error)))
        worker.finished.connect(lambda: self._discard_worker(worker))
        worker.start()

    def _discard_worker(self, worker: WorkerThread) -> None:
        if worker in self.workers:
            self.workers.remove(worker)
        worker.deleteLater()

    @staticmethod
    def _clean_error(error: str) -> str:
        lines = [line.strip() for line in error.splitlines() if line.strip()]
        return lines[-1] if lines else "Unknown error"

    def _show_error(self, title: str, error: str) -> None:
        self.statusBar().showMessage("Error", 5000)
        QMessageBox.critical(self, title, self._clean_error(error))

    def test_gemini_key(self, api_key: str, model: str) -> None:
        self.settings.set_status_message("Testing Gemini connection…")
        self.statusBar().showMessage("Testing Gemini connection…")

        def success(_: object) -> None:
            self.settings.set_test_status(True, "Connection successful. Your Gemini key and model are working.")
            self.statusBar().showMessage("Gemini connection successful", 5000)

        def failure(error: str) -> None:
            self.settings.set_test_status(False, "Connection failed: " + self._clean_error(error))
            self.statusBar().showMessage("Gemini connection failed", 5000)

        self._run_worker(lambda: GeminiCoachService(api_key, model).validate_api_key(), success, failure)


    def process_current_affairs_pdf(self, month_label: str, pdf_path: str) -> None:
        key = self._api_key()
        if not key:
            return
        model = self._model()
        self.current_affairs.set_upload_busy(
            True,
            "Reading the PDF and generating MCQs with Gemini. Questions are saved after every chunk, so progress is never lost even if the app closes.",
        )
        self.statusBar().showMessage("Generating current-affairs MCQs…")

        progress_events: list[tuple[int, int, int]] = []

        def progress_callback(done: int, total: int, count: int) -> None:
            progress_events.append((done, total, count))

        progress_timer = QTimer(self)
        progress_timer.setInterval(600)

        def poll_progress() -> None:
            if progress_events:
                done, total, count = progress_events[-1]
                self.current_affairs.set_generation_progress(done, total, count)
                self.statusBar().showMessage(f"Generating MCQs: chunk {done}/{total}, {count} questions saved so far…")

        progress_timer.timeout.connect(poll_progress)
        progress_timer.start()

        def work() -> dict[str, Any]:
            from rbi_descriptive_coach.services.current_affairs import extract_and_prepare

            extraction, chunks = extract_and_prepare(pdf_path)
            total_chunks = len(chunks)
            file_name = pdf_path.replace("\\", "/").split("/")[-1]
            existing = self.repo.get_ca_document_by_hash(extraction.file_hash)

            if existing and existing.get("status") == "ready" and self.repo.count_mcq_questions(int(existing["id"])) > 0:
                return {
                    "duplicate": True,
                    "document_id": int(existing["id"]),
                    "question_count": self.repo.count_mcq_questions(int(existing["id"])),
                }

            if existing:
                # Resume an interrupted run: skip chunks that already produced questions.
                document_id = int(existing["id"])
                done_chunks = self.repo.get_processed_chunk_indexes(document_id)
                resumed = bool(done_chunks)
            else:
                document_id = self.repo.create_ca_document(
                    month_label=month_label,
                    file_name=file_name,
                    file_hash=extraction.file_hash,
                    extracted_chars=len(extraction.full_text),
                    page_count=extraction.page_count,
                )
                done_chunks = set()
                resumed = False

            progress_events.append((0, total_chunks, self.repo.count_mcq_questions(document_id)))
            service = GeminiCoachService(key, model)
            failed: list[str] = []
            inserted_total = 0

            for index, chunk in enumerate(chunks):
                if index in done_chunks:
                    progress_callback(index + 1, total_chunks, self.repo.count_mcq_questions(document_id))
                    continue
                try:
                    generation = service.generate_current_affairs_mcqs(month_label, [chunk])
                    inserted = self.repo.save_mcqs_incremental(document_id, generation["questions"], index)
                    inserted_total += inserted
                except Exception as exc:
                    failed.append(f"chunk {index + 1}: {exc}")
                progress_callback(index + 1, total_chunks, self.repo.count_mcq_questions(document_id))

            total_saved = self.repo.count_mcq_questions(document_id)
            if total_saved == 0 and failed:
                raise RuntimeError("No questions could be generated. First error: " + failed[0])
            if not failed:
                self.repo.set_ca_document_status(document_id, "ready")
            return {
                "duplicate": False,
                "document_id": document_id,
                "inserted": inserted_total,
                "total_saved": total_saved,
                "failed_chunks": failed,
                "chunk_count": total_chunks,
                "resumed": resumed,
            }

        def success(payload: object) -> None:
            progress_timer.stop()
            data = payload if isinstance(payload, dict) else {}
            if data.get("duplicate"):
                count = int(data.get("question_count") or 0)
                self.current_affairs.set_upload_busy(
                    False,
                    f"This exact PDF was already fully processed. Reusing the existing {count} stored questions instead of making another Gemini call.",
                )
                self.statusBar().showMessage("PDF already imported", 5000)
            else:
                total = int(data.get("total_saved") or 0)
                inserted = int(data.get("inserted") or 0)
                failed_chunks = data.get("failed_chunks") or []
                resumed_note = " Resumed from the previous interrupted run." if data.get("resumed") else ""
                if failed_chunks:
                    message = (
                        f"Partial import: {total} MCQs are safely stored ({inserted} new). "
                        f"{len(failed_chunks)} of {data.get('chunk_count', 0)} chunks failed — re-upload the same PDF anytime to continue exactly where it stopped. Nothing already generated will be repeated."
                    )
                else:
                    message = (
                        f"Import complete: {total} MCQs stored ({inserted} new this run), each with answer, explanation, source excerpt, and page."
                    )
                self.current_affairs.set_upload_busy(False, message + resumed_note)
                self.statusBar().showMessage("Current-affairs MCQs generated", 5000)
            self.current_affairs.refresh()

        def failure(error: str) -> None:
            progress_timer.stop()
            saved = self.repo.count_mcq_questions()
            self.current_affairs.set_upload_busy(
                False,
                f"Generation was interrupted, but the {saved} questions generated so far are safely stored. Re-upload the same PDF to resume exactly where it stopped.",
            )
            self._show_error("Current-affairs MCQ generation interrupted", error)

        self._run_worker(work, success, failure)

    def start_daily_for_paper(self, exam: str, paper: str) -> None:
        row = self.dashboard.daily_row(exam, paper)
        if row.button.is_loading():
            return

        today = date.today().isoformat()
        existing = self.repo.get_daily_question(today, exam, paper)
        if existing:
            question_id, question = existing
            self._begin_attempt(question_id, question, timed=True)
            return

        key = self._api_key()
        if not key:
            return
        row.button.start_loading("Generating")

        topic, qtype = random_topic_and_type(exam, paper)
        marks, _, _ = task_profile(exam, paper, qtype)
        request = QuestionRequest(
            exam=exam,
            paper=paper,
            topic=topic,
            question_type=qtype,
            marks=marks,
            difficulty=random.choice(DIFFICULTIES[:2]),
            current_affairs=True,
            strictness=self._strictness(),
        )
        self.generate_question(
            request,
            timed=True,
            is_daily=True,
            generation_date=today,
            on_generated=lambda question_id, question: (row.set_ready(question.topic, question.question_type)),
            on_failed=lambda: row.set_not_generated(),
        )

    def generate_question(
        self,
        request: QuestionRequest,
        timed: bool,
        is_daily: bool = False,
        generation_date: str | None = None,
        on_generated: Callable[[int, Any], None] | None = None,
        on_failed: Callable[[], None] | None = None,
    ) -> None:
        key = self._api_key()
        if not key:
            if on_failed:
                on_failed()
            return
        model = self._model()
        self.practice.set_busy(True, "Generating question with Gemini…")
        self.statusBar().showMessage("Generating question…")

        def work() -> object:
            service = GeminiCoachService(key, model)
            return service.generate_question(request)

        def success(question: object) -> None:
            self.practice.set_busy(False, "")
            question_id = self.repo.save_question(question, is_daily=is_daily, generation_date=generation_date)
            self.statusBar().showMessage("Question generated", 4000)
            if on_generated:
                on_generated(question_id, question)
            self._begin_attempt(question_id, question, timed)

        def failure(error: str) -> None:
            self.practice.set_busy(False, "Generation failed.")
            if on_failed:
                on_failed()
            self._show_error("Question generation failed", error)

        self._run_worker(work, success, failure)

    def _begin_attempt(self, question_id: int, question, timed: bool) -> None:
        mode = "timed" if timed else "untimed"
        attempt_id = self.repo.create_attempt(question_id, mode)
        self.writing.reset_submit_state()
        self.writing.load_attempt(question_id, question, attempt_id, timed)
        self.show_page("writing")

    def evaluate_attempt(self, attempt_id: int) -> None:
        key = self._api_key()
        if not key:
            self.writing.reset_submit_state()
            return
        attempt = self.repo.get_attempt(attempt_id)
        if not attempt:
            self._show_error("Missing attempt", "The attempt could not be found in the local database.")
            return
        question_record = self.repo.get_question(int(attempt["question_id"]))
        if not question_record:
            self._show_error("Missing question", "The question for this attempt could not be found.")
            return
        _, question = question_record
        context = EvaluationContext(
            question=question,
            answer_text=attempt["answer_text"],
            strictness=self._strictness(),
            time_taken_seconds=attempt.get("time_taken_seconds"),
            word_count=attempt.get("word_count"),
        )
        model = self._model()
        self.statusBar().showMessage("Evaluating answer with Gemini. This can take a minute…")
        self.writing.submit_button.start_loading("Evaluating")

        def work() -> object:
            service = GeminiCoachService(key, model)
            return service.evaluate_answer(context)

        def success(result: object) -> None:
            self.repo.save_evaluation(attempt_id, result, model)
            self.writing.reset_submit_state()
            self.statusBar().showMessage("Evaluation complete", 5000)
            self.open_existing_evaluation(attempt_id)

        def failure(error: str) -> None:
            self.writing.reset_submit_state()
            self._show_error("Evaluation failed", error)

        self._run_worker(work, success, failure)

    def open_question_for_practice(self, question_id: int, timed: bool) -> None:
        record = self.repo.get_question(question_id)
        if not record:
            QMessageBox.information(self, "Question not found", "The selected question could not be found in the local bank.")
            return
        stored_id, question = record
        self._begin_attempt(stored_id, question, timed)

    def open_existing_evaluation(self, attempt_id: int) -> None:
        if self.results.load_attempt(attempt_id):
            self.show_page("results")
        else:
            QMessageBox.information(self, "No evaluation", "This attempt does not have a completed evaluation yet.")

    def closeEvent(self, event) -> None:  # type: ignore[override]
        running = [worker for worker in self.workers if worker.isRunning()]
        if running:
            QMessageBox.information(
                self,
                "AI operation in progress",
                "Please wait for question generation or evaluation to finish before closing the app.",
            )
            event.ignore()
            return
        self.writing.flush_draft()
        super().closeEvent(event)

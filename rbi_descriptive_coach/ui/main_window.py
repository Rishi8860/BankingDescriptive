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
    QDialog,
    QDialogButtonBox,
    QComboBox,
    QSpinBox,
)

from rbi_descriptive_coach.agents.workflows import GeminiCoachService
from rbi_descriptive_coach.config import (
    APP_NAME,
    DEFAULT_MODEL,
    DIFFICULTIES,
    EXAM_CHOICES,
    papers_for_exam,
    random_topic_and_type,
    task_profile,
)
from rbi_descriptive_coach.models import EvaluationContext, QuestionRequest
from rbi_descriptive_coach.services.keyring_service import ApiKeyStore, import_pending_installer_key
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.current_affairs_page import CurrentAffairsPage
from rbi_descriptive_coach.ui.icons import nav_icon
from rbi_descriptive_coach.ui.study_mode import StudyModeWindow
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
            ("Dashboard", "dashboard", "dashboard"),
            ("Custom practice", "practice", "practice"),
            ("Answer editor", "writing", "write"),
            ("Question bank", "question_bank", "bank"),
            ("Current affairs", "current_affairs", "newspaper"),
            ("Progress log", "progress", "progress"),
            ("Settings", "settings", "settings"),
        ]
        for label, key, icon_name in self.nav_items:
            item = QListWidgetItem(nav_icon(icon_name), label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.nav.addItem(item)
        self.nav.setCurrentRow(0)

        nav_container = QWidget()
        nav_container.setObjectName("navContainer")
        # Plain QWidget does not paint stylesheet backgrounds without this attribute.
        nav_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        nav_container.setFixedWidth(232)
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
        credit = QLabel("Created by Rishi Kumar")
        credit.setObjectName("footerCredit")
        self.statusBar().addPermanentWidget(credit)
        self._study_window = None
        if import_pending_installer_key(self.key_store):
            self.statusBar().showMessage("Gemini API key imported from installer", 6000)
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
        self.dashboard.study_mode_requested.connect(self.start_study_mode)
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
        # Design tokens from design-system/banking-descriptive-coach/MASTER.md
        # (Minimalism & Swiss Style - trust navy + premium gold)
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background: #F8FAFC;
                color: #020617;
                font-size: 14px;
            }

            /* ---- Sidebar (primary navy #0F172A) ---- */
            QWidget#navContainer { background: #0F172A; }
            QLabel#brandLabel {
                background: transparent;
                color: white; font-size: 16px; font-weight: 700;
                padding: 26px 18px 18px 18px; border-bottom: 1px solid #1E293B;
            }
            QListWidget#navList {
                background: #0F172A; color: #CBD5E1; border: none; padding: 14px 10px; font-size: 14px;
                outline: none;
            }
            QListWidget#navList::item { padding: 11px 12px; border-radius: 8px; margin: 3px 0; }
            QListWidget#navList::item:hover { background: #1E293B; color: white; }
            QListWidget#navList::item:selected {
                background: #1E3A8A; color: white; font-weight: 600;
                border-left: 3px solid #A16207;
            }

            /* ---- Typography ---- */
            QLabel#pageTitle { font-size: 24px; font-weight: 700; color: #020617; }
            QLabel#sectionTitle { font-size: 16px; font-weight: 600; color: #0F172A; }
            QLabel#muted { color: #475569; }
            QLabel#statValue { font-size: 23px; font-weight: 700; color: #1E3A8A; }
            QLabel#timerLabel { font-size: 16px; font-weight: 700; color: #A16207; }
            QLabel#noticeLabel {
                color: #78350F; background: #FFFBEB; border: 1px solid #FDE68A;
                border-radius: 8px; padding: 10px 12px;
            }

            /* ---- Cards (Swiss minimal: white, 1px border, sharp corners) ---- */
            QFrame#card, QLabel#card {
                background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 16px;
            }
            QFrame#dailyRow {
                background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px;
            }
            QFrame#dailyRow:hover { border: 1px solid #94A3B8; }
            QLabel#dailyRowTitle { font-weight: 600; color: #020617; }

            /* ---- Inputs ---- */
            QTextEdit, QTextBrowser, QLineEdit, QComboBox, QSpinBox, QTableWidget, QListWidget {
                background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 8px;
                selection-background-color: #DBEAFE; selection-color: #020617;
            }
            QComboBox::drop-down { border: none; width: 22px; }
            QTextEdit:focus, QTextBrowser:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
            QTableWidget:focus, QListWidget:focus {
                border: 2px solid #0F172A;
            }
            QTextEdit#questionBox { background: #EFF6FF; border: 1px solid #BFDBFE; font-weight: 600; }
            QTextEdit#answerReview { line-height: 160%; font-size: 15px; padding: 14px; }
            QListWidget::item { border-radius: 8px; margin: 5px 2px; padding: 0px; }
            QListWidget::item:selected { background: transparent; border: 2px solid #1E3A8A; }

            /* ---- Buttons: gold CTA per design tokens ---- */
            QPushButton {
                background: #E8ECF1; color: #0F172A; border: none; border-radius: 8px;
                padding: 10px 16px; font-weight: 600;
            }
            QPushButton:hover { background: #DDE3EA; }
            QPushButton:pressed { background: #CBD5E1; }
            QPushButton:disabled { background: #F1F5F9; color: #94A3B8; }
            QPushButton#primaryAction { background: #A16207; color: #FFFFFF; }
            QPushButton#primaryAction:hover { background: #854D06; }
            QPushButton#primaryAction:pressed { background: #713F12; }
            QPushButton#primaryAction:disabled { background: #D6C9A8; color: #F8FAFC; }
            QPushButton#secondaryAction { background: #E8ECF1; color: #0F172A; }
            QPushButton#secondaryAction:hover { background: #DDE3EA; }
            QPushButton#dangerButton { background: #FEE2E2; color: #B91C1C; }
            QPushButton#dangerButton:hover { background: #FECACA; }

            /* ---- Scroll areas & bars ---- */
            QScrollArea#pageScroll { background: transparent; border: none; }
            QScrollArea#pageScroll > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
            QScrollBar::handle:vertical { background: #CBD5E1; border-radius: 5px; min-height: 28px; }
            QScrollBar::handle:vertical:hover { background: #94A3B8; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
            QScrollBar::handle:horizontal { background: #CBD5E1; border-radius: 5px; min-width: 28px; }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

            /* ---- Tabs & tables ---- */
            QTabWidget::pane { border: 1px solid #E2E8F0; border-radius: 8px; background: #FFFFFF; top: -1px; }
            QTabBar::tab {
                padding: 9px 16px; margin-right: 4px; background: #E8ECF1; color: #475569;
                border-top-left-radius: 8px; border-top-right-radius: 8px; font-weight: 600;
            }
            QTabBar::tab:selected { background: #FFFFFF; color: #1E3A8A; }
            QTabBar::tab:hover:!selected { background: #DDE3EA; }
            QHeaderView::section {
                background: #F8FAFC; border: none; border-bottom: 1px solid #E2E8F0; padding: 9px; font-weight: 600;
                color: #475569;
            }
            QTableWidget { gridline-color: #F1F5F9; }
            QTableWidget::item:selected { background: #DBEAFE; color: #020617; }

            /* ---- Progress bars ---- */
            QProgressBar {
                background: #E8ECF1; border: none; border-radius: 6px; height: 12px;
                text-align: center; color: #475569; font-size: 11px;
            }
            QProgressBar::chunk { background: #A16207; border-radius: 6px; }

            /* ---- Radio/checkbox spacing ---- */
            QRadioButton, QCheckBox { spacing: 8px; padding: 3px 0; }
            QRadioButton::indicator, QCheckBox::indicator { width: 16px; height: 16px; }

            /* ---- Status bar ---- */
            QStatusBar { background: #0F172A; color: #CBD5E1; }
            QLabel#footerCredit {
                background: transparent;
                color: #94A3B8;
                font-size: 12px;
                padding: 4px 16px 4px 8px;
                border-left: 1px solid #1E293B;
                margin-left: 8px;
            }
            """
        )

    def show_page(self, key: str) -> None:
        self.stack.setCurrentIndex(self.page_indexes[key])
        for row, (_label, nav_key, _icon) in enumerate(self.nav_items):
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

            # Archive the PDF so users can later open the exact source file per question.
            try:
                from rbi_descriptive_coach.services.current_affairs import archive_pdf

                if existing and existing.get("stored_file_path"):
                    pass  # already archived
                else:
                    stored_path = archive_pdf(pdf_path, extraction.file_hash)
                    self.repo.set_ca_document_file_path(document_id, stored_path)
            except Exception:
                pass  # archiving is a convenience; never block generation on a copy failure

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

    # ---- Study mode (locked fullscreen test) ----
    def _study_strikes_today(self) -> int:
        key = f"study_strikes:{date.today().isoformat()}"
        try:
            return int(self.repo.get_setting(key, "0") or "0")
        except ValueError:
            return 0

    def _add_study_strike(self) -> int:
        key = f"study_strikes:{date.today().isoformat()}"
        strikes = self._study_strikes_today() + 1
        self.repo.set_setting(key, str(strikes))
        return strikes

    def start_study_mode(self) -> None:
        if self._study_window is not None:
            QMessageBox.information(self, "Study mode active", "A study-mode test is already in progress.")
            return
        strikes = self._study_strikes_today()
        if strikes >= 3:
            QMessageBox.warning(
                self,
                "Study mode locked for today",
                "You have already cancelled 3 study-mode tests today. Completed tests never count against you — "
                "finish a test to keep practicing as much as you want. The limit resets tomorrow.",
            )
            return
        if self._api_key() is None:
            return

        remaining = 3 - strikes
        rules = (
            "Study mode locks the whole screen until you submit your answer.\n\n"
            "- If you cancel, press Escape, or leave the window for more than 10 seconds, the test is cancelled.\n"
            f"- You can cancel at most 3 times per day (cancellations left today: {remaining}).\n"
            "- Completed tests never count toward the limit — finish as many as you like.\n\n"
            "Continue?"
        )
        if QMessageBox.question(self, "Study mode rules", rules) != QMessageBox.StandardButton.Yes:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Study mode setup")
        form = QVBoxLayout(dialog)
        exam_combo = QComboBox()
        exam_combo.addItems(EXAM_CHOICES)
        paper_combo = QComboBox()
        minutes_spin = QSpinBox()
        minutes_spin.setRange(5, 120)
        minutes_spin.setValue(30)
        minutes_spin.setSuffix(" minutes")

        def refresh_papers() -> None:
            paper_combo.clear()
            paper_combo.addItems(papers_for_exam(exam_combo.currentText()))

        exam_combo.currentTextChanged.connect(refresh_papers)
        refresh_papers()
        for label, widget in (("Exam", exam_combo), ("Paper", paper_combo), ("Time limit", minutes_spin)):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addWidget(widget, stretch=1)
            form.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        exam = exam_combo.currentText()
        paper = paper_combo.currentText()
        minutes = minutes_spin.value()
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
        key = self._api_key()
        model = self._model()
        self.statusBar().showMessage("Generating study-mode question…")

        def work() -> object:
            return GeminiCoachService(key, model).generate_question(request)

        def success(question: object) -> None:
            question_id = self.repo.save_question(question, is_daily=False, generation_date=None)
            attempt_id = self.repo.create_attempt(question_id, "timed")
            self._study_window = StudyModeWindow(question, attempt_id, minutes)
            self._study_window.submitted.connect(self._study_submitted)
            self._study_window.cancelled.connect(self._study_cancelled)
            self._study_window.destroyed.connect(self._study_window_closed)
            self._study_window.start()
            self.statusBar().showMessage("Study mode active — screen locked until submission")

        self._run_worker(work, success)

    def _study_submitted(self, attempt_id: int, answer: str, elapsed_seconds: int) -> None:
        self.repo.submit_attempt(attempt_id, answer, elapsed_seconds)
        self.statusBar().showMessage("Study test completed — evaluating", 5000)
        self.show_page("writing")
        self.evaluate_attempt(attempt_id)

    def _study_cancelled(self) -> None:
        strikes = self._add_study_strike()
        left = max(0, 3 - strikes)
        QMessageBox.warning(
            self,
            "Test cancelled",
            f"The study-mode test was cancelled with no score. Cancellations left today: {left}.",
        )
        self.statusBar().showMessage("Study-mode test cancelled", 5000)

    def _study_window_closed(self) -> None:
        self._study_window = None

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

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from rbi_descriptive_coach.storage.repository import Repository


class QuestionBankPage(QWidget):
    practice_requested = Signal(int, bool)

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.rows: list[dict] = []

        title = QLabel("Question bank")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Every Gemini-generated question is cached locally. Reattempt questions under timed or untimed conditions.")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setObjectName("secondaryAction")
        self.timed_button = QPushButton("Practice timed")
        self.timed_button.setObjectName("primaryAction")
        self.untimed_button = QPushButton("Practice untimed")
        self.untimed_button.setObjectName("secondaryAction")
        self.count_label = QLabel()
        self.count_label.setObjectName("muted")

        controls = QHBoxLayout()
        controls.addWidget(self.refresh_button)
        controls.addWidget(self.timed_button)
        controls.addWidget(self.untimed_button)
        controls.addWidget(self.count_label)
        controls.addStretch(1)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Created", "Exam", "Paper", "Topic", "Type", "Marks", "Question"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self._practice_timed)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addLayout(controls)
        layout.addWidget(self.table, stretch=1)

        self.refresh_button.clicked.connect(self.refresh)
        self.timed_button.clicked.connect(self._practice_timed)
        self.untimed_button.clicked.connect(self._practice_untimed)
        self.refresh()

    @staticmethod
    def _format_date(value: str | None) -> str:
        if not value:
            return "—"
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%d %b %Y")
        except Exception:
            return value[:10]

    def refresh(self) -> None:
        self.rows = self.repo.list_questions()
        self.count_label.setText(f"{len(self.rows)} saved question(s)")
        self.table.setRowCount(len(self.rows))
        for row, item in enumerate(self.rows):
            values = [
                self._format_date(item.get("created_at")),
                item.get("exam", ""),
                item.get("paper", ""),
                item.get("topic", ""),
                item.get("question_type", ""),
                str(item.get("marks", "")),
                item.get("question_text", ""),
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if col == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                self.table.setItem(row, col, cell)
        self.table.resizeRowsToContents()

    def _selected_question_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.rows):
            return None
        return int(self.rows[row]["id"])

    def _practice_timed(self) -> None:
        question_id = self._selected_question_id()
        if question_id is not None:
            self.practice_requested.emit(question_id, True)

    def _practice_untimed(self) -> None:
        question_id = self._selected_question_id()
        if question_id is not None:
            self.practice_requested.emit(question_id, False)

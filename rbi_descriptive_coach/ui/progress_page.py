from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from rbi_descriptive_coach.storage.repository import Repository


class ProgressPage(QWidget):
    open_attempt_requested = Signal(int)

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.rows: list[dict] = []

        title = QLabel("Progress log")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Review previous attempts and reopen evaluations. Scores are practice estimates from Gemini, not official RBI marks.")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")

        self.summary = QLabel()
        self.summary.setObjectName("card")
        self.summary.setWordWrap(True)

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setObjectName("secondaryAction")
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["Date", "Exam", "Paper", "Topic", "Type", "Score", "Band", "Words"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self._open_current)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.refresh_button)
        layout.addWidget(self.summary)
        layout.addWidget(self.table, stretch=1)

        self.refresh_button.clicked.connect(self.refresh)
        self.refresh()

    @staticmethod
    def _format_date(value: str | None) -> str:
        if not value:
            return "—"
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%d %b %Y %H:%M")
        except Exception:
            return value[:16]

    def refresh(self) -> None:
        self.rows = self.repo.list_attempt_summaries()
        stats = self.repo.progress_stats()
        average = stats.get("average_percent")
        lines = [f"Evaluated attempts: {stats.get('evaluated_attempts', 0)}"]
        if average is not None:
            lines[0] += f" • Average: {average:.1f}%"
        topics = stats.get("by_topic", [])
        if topics:
            weakest_topic = topics[0]
            lines.append(f"Lowest-scoring topic: {weakest_topic['topic']} ({weakest_topic['avg_score']:.1f}% across {weakest_topic['attempts']} attempt(s)).")
        weaknesses = stats.get("common_weaknesses", [])
        if weaknesses:
            rendered = "; ".join(f"{item['weakness']} ({item['count']}×)" for item in weaknesses[:3])
            lines.append(f"Recurring feedback: {rendered}")
        self.summary.setText("\n".join(lines))
        self.table.setRowCount(len(self.rows))
        for row, item in enumerate(self.rows):
            score = "Pending"
            if item.get("total_score") is not None:
                score = f"{item['total_score']:g}/{item['max_score']:g}"
            values = [
                self._format_date(item.get("submitted_at")),
                item.get("exam", ""),
                item.get("paper", ""),
                item.get("topic", ""),
                item.get("question_type", ""),
                score,
                item.get("performance_band") or "—",
                str(item.get("word_count") or 0),
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if col == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item["attempt_id"])
                self.table.setItem(row, col, cell)
        self.table.resizeRowsToContents()

    def _open_current(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.rows):
            return
        self.open_attempt_requested.emit(int(self.rows[row]["attempt_id"]))

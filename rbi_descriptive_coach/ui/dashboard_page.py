from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from rbi_descriptive_coach.config import DAILY_PAPERS
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.widgets import LoadingButton, apply_card_shadow


class StatCard(QFrame):
    def __init__(self, title: str, value: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.title_label = QLabel(title)
        self.title_label.setObjectName("muted")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("statValue")
        layout = QVBoxLayout(self)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        apply_card_shadow(self)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class DailyPaperRow(QFrame):
    """One row in the 'Today's practice' card for a single (exam, paper) pair."""

    start_requested = Signal(str, str)

    def __init__(self, exam: str, paper: str, parent=None):
        super().__init__(parent)
        self.exam = exam
        self.paper = paper
        self.setObjectName("dailyRow")

        self.name_label = QLabel(f"{exam} · {paper}")
        self.name_label.setObjectName("dailyRowTitle")
        self.name_label.setMinimumWidth(260)

        self.status_label = QLabel("Not generated yet today")
        self.status_label.setObjectName("muted")
        self.status_label.setWordWrap(True)

        self.button = LoadingButton("Start")
        self.button.setObjectName("primaryAction")
        self.button.setMinimumWidth(110)
        self.button.setMinimumHeight(36)
        self.button.clicked.connect(lambda: self.start_requested.emit(self.exam, self.paper))

        text_column = QVBoxLayout()
        text_column.setSpacing(2)
        text_column.addWidget(self.name_label)
        text_column.addWidget(self.status_label)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        row.addLayout(text_column, stretch=1)
        row.addWidget(self.button)

    def set_ready(self, topic: str, question_type: str) -> None:
        self.status_label.setText(f"Ready: {question_type} — {topic}")
        self.button.stop_loading("Continue")

    def set_not_generated(self) -> None:
        self.status_label.setText("Not generated yet today")
        self.button.stop_loading("Start")


class DashboardPage(QWidget):
    daily_paper_requested = Signal(str, str)
    custom_practice_requested = Signal()
    study_mode_requested = Signal()
    progress_requested = Signal()
    settings_requested = Signal()

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo

        title = QLabel("RBI Grade B & IBPS/SBI PO Descriptive Coach")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Generate exam-style questions, write under exam conditions, receive Gemini-powered "
            "examiner feedback, and track your improvement locally."
        )
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")

        self.attempts_card = StatCard("Evaluated attempts", "0")
        self.average_card = StatCard("Average score", "—")
        self.paper_card = StatCard("Best paper", "—")
        self.recent_card = StatCard("Recent trend", "—")

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        grid.addWidget(self.attempts_card, 0, 0)
        grid.addWidget(self.average_card, 0, 1)
        grid.addWidget(self.paper_card, 0, 2)
        grid.addWidget(self.recent_card, 0, 3)

        self.daily_card = QFrame()
        self.daily_card.setObjectName("card")
        daily_layout = QVBoxLayout(self.daily_card)
        daily_layout.setSpacing(10)
        daily_heading = QLabel("Today's practice")
        daily_heading.setObjectName("sectionTitle")
        daily_sub = QLabel(
            "One fresh question is generated per paper, per day. Opening the same paper again today "
            "reopens that same question instead of generating a new one."
        )
        daily_sub.setWordWrap(True)
        daily_sub.setObjectName("muted")
        daily_layout.addWidget(daily_heading)
        daily_layout.addWidget(daily_sub)

        self.daily_rows: dict[tuple[str, str], DailyPaperRow] = {}
        for exam, paper in DAILY_PAPERS:
            row = DailyPaperRow(exam, paper)
            row.start_requested.connect(self.daily_paper_requested)
            daily_layout.addWidget(row)
            self.daily_rows[(exam, paper)] = row
        apply_card_shadow(self.daily_card)

        self.custom_button = QPushButton("Custom practice")
        self.study_button = QPushButton("Study mode (locked test)")
        self.progress_button = QPushButton("View progress")
        self.settings_button = QPushButton("Settings")
        self.settings_button.setObjectName("secondaryAction")
        self.custom_button.setObjectName("secondaryAction")
        self.study_button.setObjectName("primaryAction")
        self.progress_button.setObjectName("secondaryAction")
        for button in [self.custom_button, self.progress_button, self.settings_button]:
            button.setMinimumHeight(44)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addWidget(self.custom_button)
        actions.addWidget(self.study_button)

        actions.addWidget(self.progress_button)
        actions.addWidget(self.settings_button)
        actions.addStretch(1)

        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setObjectName("noticeLabel")

        self.insights = QFrame()
        self.insights.setObjectName("card")
        self.insights_label = QLabel("No evaluated attempts yet. Start with one question to build your progress baseline.")
        self.insights_label.setWordWrap(True)
        insights_layout = QVBoxLayout(self.insights)
        insights_heading = QLabel("Your progress at a glance")
        insights_heading.setObjectName("sectionTitle")
        insights_layout.addWidget(insights_heading)
        insights_layout.addWidget(self.insights_label)
        apply_card_shadow(self.insights)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(18)
        layout.addLayout(grid)
        layout.addSpacing(18)
        layout.addWidget(self.daily_card)
        layout.addSpacing(14)
        layout.addLayout(actions)
        layout.addWidget(self.notice)
        layout.addSpacing(18)
        layout.addWidget(self.insights)
        layout.addStretch(1)

        self.custom_button.clicked.connect(self.custom_practice_requested)
        self.study_button.clicked.connect(self.study_mode_requested)
        self.progress_button.clicked.connect(self.progress_requested)
        self.settings_button.clicked.connect(self.settings_requested)
        self.refresh()

    def daily_row(self, exam: str, paper: str) -> DailyPaperRow:
        return self.daily_rows[(exam, paper)]

    def refresh(self) -> None:
        today = date.today().isoformat()
        for (exam, paper), row in self.daily_rows.items():
            if row.button.is_loading():
                continue
            existing = self.repo.get_daily_question(today, exam, paper)
            if existing:
                _, question = existing
                row.set_ready(question.topic, question.question_type)
            else:
                row.set_not_generated()

        stats = self.repo.progress_stats()
        attempts = stats.get("evaluated_attempts", 0)
        average = stats.get("average_percent")
        self.attempts_card.set_value(str(attempts))
        self.average_card.set_value(f"{average:.1f}%" if average is not None else "—")

        by_paper = stats.get("by_paper", [])
        if by_paper:
            best = by_paper[0]
            self.paper_card.set_value(f"{best['paper']}\n{best['avg_score']:.1f}%")
        else:
            self.paper_card.set_value("—")

        recent = stats.get("recent_scores", [])
        if len(recent) >= 2:
            first = recent[0]["percent"]
            last = recent[-1]["percent"]
            delta = last - first
            direction = "↑" if delta >= 0 else "↓"
            self.recent_card.set_value(f"{direction} {abs(delta):.1f} pts")
        elif recent:
            self.recent_card.set_value(f"{recent[-1]['percent']:.1f}%")
        else:
            self.recent_card.set_value("—")

        if attempts:
            lines = [f"You have {attempts} evaluated attempt(s)."]
            if average is not None:
                lines.append(f"Your overall average is {average:.1f}%.")
            weakest = min(by_paper, key=lambda row: row["avg_score"], default=None)
            if weakest:
                lines.append(f"Focus area: {weakest['paper']} is currently your lowest-scoring paper at {weakest['avg_score']:.1f}%.")
            self.insights_label.setText(" ".join(lines))
        else:
            self.insights_label.setText("No evaluated attempts yet. Start with one question to build your progress baseline.")

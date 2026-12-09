from __future__ import annotations

import html
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from rbi_descriptive_coach.models import EvaluationResult, ImprovementSpan
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.widgets import apply_card_shadow


SEVERITY_COLORS = {
    "high": "#fecaca",
    "medium": "#fed7aa",
    "low": "#bfdbfe",
    "positive": "#bbf7d0",
}
SEVERITY_TEXT_COLORS = {
    "high": "#7f1d1d",
    "medium": "#7c2d12",
    "low": "#1e3a8a",
    "positive": "#14532d",
}
SEVERITY_LABELS = {
    "high": "Conceptual / relevance issue",
    "medium": "Needs more analysis",
    "low": "Language / style",
    "positive": "Strong line",
}


class IssueCardWidget(QFrame):
    """A single, well-spaced feedback card shown inside the inline-feedback list."""

    def __init__(self, span: ImprovementSpan, parent=None):
        super().__init__(parent)
        self.setObjectName("issueCard")
        bg = SEVERITY_COLORS.get(span.severity, "#e5e7eb")
        fg = SEVERITY_TEXT_COLORS.get(span.severity, "#1f2937")
        self.setStyleSheet(
            f"QFrame#issueCard {{ background: {bg}; border-radius: 10px; border: 1px solid rgba(0,0,0,0.06); }}"
        )

        badge = QLabel(SEVERITY_LABELS.get(span.severity, span.severity.title()))
        badge.setStyleSheet(f"color: {fg}; font-weight: 700; font-size: 11px; letter-spacing: 0.3px;")

        type_label = QLabel(span.issue_type.replace("_", " ").title())
        type_label.setStyleSheet(f"color: {fg}; font-size: 11px; opacity: 0.85;")

        header = QHBoxLayout()
        header.setSpacing(8)
        header.addWidget(badge)
        header.addStretch(1)
        header.addWidget(type_label)

        snippet_text = span.exact_text.strip()
        if len(snippet_text) > 160:
            snippet_text = snippet_text[:157].rstrip() + "…"
        snippet = QLabel(f"“{snippet_text}”" if snippet_text else "(quoted text unavailable)")
        snippet.setWordWrap(True)
        snippet.setStyleSheet(f"color: {fg}; font-size: 13px; font-style: italic;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        layout.addLayout(header)
        layout.addWidget(snippet)


class ResultsPage(QWidget):
    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.result: EvaluationResult | None = None
        self.spans: list[ImprovementSpan] = []

        self.title = QLabel("Evaluation")
        self.title.setObjectName("pageTitle")
        self.score_label = QLabel("—")
        self.score_label.setObjectName("statValue")
        self.band_label = QLabel("")
        self.band_label.setObjectName("muted")
        self.summary_browser = QTextBrowser()
        self.summary_browser.setMaximumHeight(115)
        self.summary_browser.setStyleSheet("QTextBrowser { padding: 10px; line-height: 145%; }")

        header_frame = QFrame()
        header_frame.setObjectName("card")
        apply_card_shadow(header_frame)
        header_layout = QVBoxLayout(header_frame)
        score_row = QHBoxLayout()
        score_row.addWidget(self.score_label)
        score_row.addWidget(self.band_label)
        score_row.addStretch(1)
        header_layout.addLayout(score_row)
        header_layout.addWidget(self.summary_browser)

        self.answer_view = QTextEdit()
        self.answer_view.setReadOnly(True)
        self.answer_view.setObjectName("answerReview")

        self.issue_list = QListWidget()
        self.issue_list.setSpacing(8)
        self.issue_list.setFrameShape(QFrame.Shape.NoFrame)
        self.issue_list.setStyleSheet("QListWidget { background: transparent; border: none; padding: 2px; }")
        self.issue_details = QTextBrowser()
        self.issue_details.setStyleSheet("QTextBrowser { padding: 16px; line-height: 150%; }")
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(14, 0, 0, 0)
        right_layout.setSpacing(10)
        issues_title = QLabel("Inline feedback")
        issues_title.setObjectName("sectionTitle")
        legend = QLabel("Click a card below to see the full explanation and suggested rewrite.")
        legend.setWordWrap(True)
        legend.setObjectName("muted")
        right_layout.addWidget(issues_title)
        right_layout.addWidget(legend)
        right_layout.addWidget(self.issue_list, 1)
        right_layout.addWidget(self.issue_details, 2)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.answer_view)
        splitter.addWidget(right_panel)
        splitter.setHandleWidth(18)
        splitter.setSizes([640, 440])

        self.tabs = QTabWidget()
        self.section_table = QTableWidget(0, 4)
        self.section_table.setHorizontalHeaderLabels(["Criterion", "Score", "Max", "Feedback"])
        self.section_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.section_table.verticalHeader().setVisible(False)
        self.model_answer = QTextBrowser()
        self.model_answer.setStyleSheet("QTextBrowser { padding: 16px; line-height: 150%; }")
        self.improved_answer = QTextBrowser()
        self.improved_answer.setStyleSheet("QTextBrowser { padding: 16px; line-height: 150%; }")
        self.overview_browser = QTextBrowser()
        self.tabs.addTab(splitter, "Highlighted answer")
        self.tabs.addTab(self.overview_browser, "Examiner overview")
        self.tabs.addTab(self.section_table, "Section scores")
        self.tabs.addTab(self.model_answer, "Model answer")
        self.tabs.addTab(self.improved_answer, "Improved answer")

        layout = QVBoxLayout(self)
        layout.addWidget(self.title)
        layout.addWidget(header_frame)
        layout.addWidget(self.tabs, stretch=1)

        self.issue_list.currentRowChanged.connect(self._show_issue)

    def load_attempt(self, attempt_id: int) -> bool:
        attempt = self.repo.get_attempt(attempt_id)
        evaluation_row = self.repo.get_evaluation_for_attempt(attempt_id)
        if not attempt or not evaluation_row:
            return False
        self.result = EvaluationResult.model_validate(json.loads(evaluation_row["raw_json"]))
        answer = attempt["answer_text"]
        self.score_label.setText(f"{self.result.total_score:g} / {self.result.max_score:g}")
        self.band_label.setText(self.result.performance_band)
        self.summary_browser.setPlainText(self.result.summary)
        self._render_answer(answer, self.result.improvement_spans)
        self._render_issues(self.result.improvement_spans)
        self._render_overview()
        self._render_section_scores()
        self.model_answer.setPlainText(self.result.model_answer)
        self.improved_answer.setPlainText(self.result.improved_answer or "No full improved answer was returned.")
        return True

    def _render_answer(self, answer: str, spans: list[ImprovementSpan]) -> None:
        self.answer_view.setPlainText(answer)
        document = self.answer_view.document()
        ordered = sorted(
            [span for span in spans if span.start_index is not None and span.end_index is not None],
            key=lambda span: span.start_index or 0,
        )
        for span in ordered:
            start = max(0, int(span.start_index or 0))
            end = min(len(answer), int(span.end_index or 0))
            if end <= start:
                continue
            cursor = QTextCursor(document)
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(SEVERITY_COLORS.get(span.severity, "#e5e7eb")))
            cursor.mergeCharFormat(fmt)

    def _render_issues(self, spans: list[ImprovementSpan]) -> None:
        self.spans = spans
        self.issue_list.clear()
        self.issue_details.clear()
        for index, span in enumerate(spans):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, index)
            card = IssueCardWidget(span)
            item.setSizeHint(card.sizeHint())
            self.issue_list.addItem(item)
            self.issue_list.setItemWidget(item, card)
        if spans:
            self.issue_list.setCurrentRow(0)
        else:
            self.issue_details.setHtml(
                "<p style='color:#64748b; padding: 8px 2px;'>No inline spans were returned. "
                "Review the examiner overview tab instead.</p>"
            )

    def _show_issue(self, row: int) -> None:
        if row < 0 or row >= len(self.spans):
            return
        span = self.spans[row]
        status = "highlighted in your answer" if span.start_index is not None else "could not be matched exactly, so it is not highlighted"
        label_style = "margin: 0 0 4px 0; font-weight: 700; color: #1e293b;"
        body_style = "margin: 0 0 14px 0; line-height: 150%;"
        body = (
            f"<div style='{label_style}'>{html.escape(SEVERITY_LABELS.get(span.severity, span.severity.title()))}"
            f" — {html.escape(span.issue_type.replace('_', ' ').title())}</div>"
            f"<div style='color:#6b7280; margin-bottom: 14px;'>{html.escape(status)}</div>"
            f"<p style='{label_style}'>Quoted text</p><p style='{body_style}'>“{html.escape(span.exact_text)}”</p>"
            f"<p style='{label_style}'>Problem</p><p style='{body_style}'>{html.escape(span.problem)}</p>"
            f"<p style='{label_style}'>How to improve</p><p style='{body_style}'>{html.escape(span.suggestion)}</p>"
        )
        if span.rewrite:
            body += f"<p style='{label_style}'>Suggested rewrite</p><p style='{body_style}'>{html.escape(span.rewrite)}</p>"
        self.issue_details.setHtml(body)

    def _render_overview(self) -> None:
        if not self.result:
            return

        heading_style = "margin: 18px 0 8px 0; color: #1e293b;"
        paragraph_style = "margin: 0 0 8px 0; line-height: 150%;"
        list_style = "margin: 0 0 8px 0; padding-left: 20px; line-height: 150%;"

        def bullets(items: list[str]) -> str:
            if not items:
                return f"<p style='{paragraph_style} color:#94a3b8;'>None reported.</p>"
            rendered = "".join(f"<li style='margin-bottom: 4px;'>{html.escape(item)}</li>" for item in items)
            return f"<ul style='{list_style}'>{rendered}</ul>"

        self.overview_browser.setStyleSheet("QTextBrowser { padding: 16px; }")
        self.overview_browser.setHtml(
            f"<h3 style='{heading_style} margin-top: 0;'>Examiner summary</h3>"
            f"<p style='{paragraph_style}'>{html.escape(self.result.summary)}</p>"
            f"<h3 style='{heading_style}'>Strengths</h3>{bullets(self.result.strengths)}"
            f"<h3 style='{heading_style}'>Weaknesses</h3>{bullets(self.result.weaknesses)}"
            f"<h3 style='{heading_style}'>Missing elements</h3>{bullets(self.result.missing_elements)}"
            f"<h3 style='{heading_style}'>Practical examiner tips</h3>{bullets(self.result.examiner_tips)}"
        )

    def _render_section_scores(self) -> None:
        if not self.result:
            return
        rows = self.result.section_scores
        self.section_table.setRowCount(len(rows))
        for row, section in enumerate(rows):
            self.section_table.setItem(row, 0, QTableWidgetItem(section.name))
            self.section_table.setItem(row, 1, QTableWidgetItem(f"{section.score:g}"))
            self.section_table.setItem(row, 2, QTableWidgetItem(f"{section.max_score:g}"))
            self.section_table.setItem(row, 3, QTableWidgetItem(section.feedback))
        self.section_table.resizeRowsToContents()

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from rbi_descriptive_coach.config import (
    DIFFICULTIES,
    ENGLISH_GENERAL_TOPICS,
    ENGLISH_TASKS,
    ESI_TOPICS,
    EXAM_CHOICES,
    EXAM_IBPS,
    FM_TOPICS,
    IBPS_ESSAY_TOPICS,
    IBPS_LETTER_TOPICS,
    IBPS_TASK_TYPES,
    papers_for_exam,
    task_profile,
)
from rbi_descriptive_coach.models import QuestionRequest
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.widgets import LoadingButton


class PracticePage(QWidget):
    generation_requested = Signal(object, bool)

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo

        title = QLabel("Custom practice")
        title.setObjectName("pageTitle")
        subtitle = QLabel(
            "Choose an exam, paper, and topic, then generate a fresh question with Gemini. "
            "Generated questions are saved locally so you can reattempt them later."
        )
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")

        self.exam_combo = QComboBox()
        self.exam_combo.addItems(EXAM_CHOICES)
        self.paper_combo = QComboBox()
        self.topic_combo = QComboBox()
        self.topic_combo.setEditable(True)
        self.type_combo = QComboBox()
        self.marks_spin = QSpinBox()
        self.marks_spin.setRange(5, 100)
        self.marks_spin.setValue(15)
        self.difficulty_combo = QComboBox()
        self.difficulty_combo.addItems(DIFFICULTIES)
        self.difficulty_combo.setCurrentText("RBI-level difficult")
        self.current_affairs_check = QCheckBox("Give the question current-affairs orientation")
        self.current_affairs_check.setChecked(True)
        self.timed_check = QCheckBox("Use timed exam mode")
        self.timed_check.setChecked(True)

        form = QFormLayout()
        form.setSpacing(12)
        form.addRow("Exam", self.exam_combo)
        form.addRow("Paper", self.paper_combo)
        form.addRow("Topic", self.topic_combo)
        form.addRow("Question type", self.type_combo)
        form.addRow("Marks", self.marks_spin)
        form.addRow("Difficulty", self.difficulty_combo)
        form.addRow("", self.current_affairs_check)
        form.addRow("", self.timed_check)

        self.generate_button = LoadingButton("Generate question")
        self.generate_button.setObjectName("primaryAction")
        self.generate_button.setMinimumHeight(44)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("muted")
        row = QHBoxLayout()
        row.addWidget(self.generate_button)
        row.addWidget(self.status)
        row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(14)
        layout.addLayout(form)
        layout.addSpacing(10)
        layout.addLayout(row)
        layout.addStretch(1)

        self.exam_combo.currentTextChanged.connect(self._exam_changed)
        self.paper_combo.currentTextChanged.connect(self._paper_changed)
        self.type_combo.currentTextChanged.connect(self._type_changed)
        self.generate_button.clicked.connect(self._emit_generation)
        self._exam_changed(self.exam_combo.currentText())

    def _exam_changed(self, exam: str) -> None:
        self.paper_combo.blockSignals(True)
        self.paper_combo.clear()
        self.paper_combo.addItems(papers_for_exam(exam))
        self.paper_combo.blockSignals(False)
        self._paper_changed(self.paper_combo.currentText())

    def _paper_changed(self, paper: str) -> None:
        exam = self.exam_combo.currentText()
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        if exam == EXAM_IBPS:
            self.type_combo.addItems(IBPS_TASK_TYPES)
        elif paper == "Economic and Social Issues":
            self.type_combo.addItems(["15-marker analytical", "10-marker conceptual"])
        elif paper == "Finance and Management":
            self.type_combo.addItems(["15-marker analytical", "10-marker conceptual"])
        else:
            self.type_combo.addItems(ENGLISH_TASKS)
        self.type_combo.blockSignals(False)
        self._type_changed(self.type_combo.currentText())

    def _type_changed(self, question_type: str) -> None:
        exam = self.exam_combo.currentText()
        paper = self.paper_combo.currentText()
        self.topic_combo.blockSignals(True)
        self.topic_combo.clear()
        if exam == EXAM_IBPS:
            if "letter" in question_type.casefold():
                self.topic_combo.addItems(IBPS_LETTER_TOPICS)
            else:
                self.topic_combo.addItems(IBPS_ESSAY_TOPICS)
        elif paper == "Economic and Social Issues":
            self.topic_combo.addItems(ESI_TOPICS)
        elif paper == "Finance and Management":
            self.topic_combo.addItems(FM_TOPICS)
        else:
            self.topic_combo.addItems(ENGLISH_GENERAL_TOPICS)
        self.topic_combo.blockSignals(False)
        marks, _, _ = task_profile(exam, paper, question_type)
        self.marks_spin.setValue(marks)

    def _emit_generation(self) -> None:
        strictness = self.repo.get_setting("strictness", "Strict RBI examiner") or "Strict RBI examiner"
        request = QuestionRequest(
            exam=self.exam_combo.currentText(),
            paper=self.paper_combo.currentText(),
            topic=self.topic_combo.currentText().strip(),
            question_type=self.type_combo.currentText(),
            marks=self.marks_spin.value(),
            difficulty=self.difficulty_combo.currentText(),
            current_affairs=self.current_affairs_check.isChecked(),
            strictness=strictness,
        )
        self.generation_requested.emit(request, self.timed_check.isChecked())

    def set_busy(self, busy: bool, message: str = "") -> None:
        if busy:
            self.generate_button.start_loading("Generating")
        else:
            self.generate_button.stop_loading("Generate question")
        self.status.setText(message)

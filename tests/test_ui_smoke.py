import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys

from PySide6.QtWidgets import QApplication

from rbi_descriptive_coach.models import EvaluationResult, GeneratedQuestion, ImprovementSpan, SectionScore
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.results_page import ResultsPage
from rbi_descriptive_coach.ui.writing_page import WritingPage


def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_writing_and_results_pages_render(tmp_path):
    qapp()
    repo = Repository(tmp_path / "ui.db")
    question = GeneratedQuestion(
        question="Discuss the role of monetary policy in controlling inflation in India.",
        paper="Economic and Social Issues",
        topic="Monetary policy and inflation",
        question_type="15-marker analytical",
        marks=15,
        difficulty="Moderate",
        expected_points=["Framework", "Transmission", "Limits"],
        examiner_focus=["Accuracy", "Structure"],
        suggested_time_minutes=20,
        suggested_word_range="450-600 words",
    )
    question_id = repo.save_question(question)
    attempt_id = repo.create_attempt(question_id, "untimed")

    writing = WritingPage(repo)
    writing.load_attempt(question_id, question, attempt_id, timed=False)
    writing.editor.setPlainText("inflation is bad but monetary policy can help through transmission")
    writing.submit(force=True)

    evaluation = EvaluationResult(
        total_score=10.5,
        max_score=15,
        performance_band="good",
        summary="Structured but incomplete.",
        section_scores=[
            SectionScore(name="Accuracy", score=7, max_score=10, feedback="Mostly accurate"),
            SectionScore(name="Analysis", score=3.5, max_score=5, feedback="Needs depth"),
            SectionScore(name="Structure", score=2, max_score=3, feedback="Clear"),
        ],
        strengths=["Clear"],
        weaknesses=["Vague"],
        improvement_spans=[
            ImprovementSpan(
                exact_text="inflation is bad",
                start_index=0,
                end_index=15,
                issue_type="vagueness",
                severity="medium",
                problem="Too vague",
                suggestion="Explain why",
                rewrite="Inflation erodes purchasing power.",
            )
        ],
        missing_elements=[],
        examiner_tips=[],
        model_answer="Model answer",
        improved_answer="Improved answer",
    )
    repo.save_evaluation(attempt_id, evaluation, "test-model")
    results = ResultsPage(repo)
    assert results.load_attempt(attempt_id)
    assert results.score_label.text() == "10.5 / 15"
    assert results.issue_list.count() == 1

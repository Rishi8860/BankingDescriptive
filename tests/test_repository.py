from rbi_descriptive_coach.models import EvaluationResult, GeneratedQuestion, ImprovementSpan, SectionScore
from rbi_descriptive_coach.storage.repository import Repository


def sample_question() -> GeneratedQuestion:
    return GeneratedQuestion(
        question="Discuss the role of monetary policy in controlling inflation in India.",
        paper="Economic and Social Issues",
        topic="Monetary policy and inflation",
        question_type="15-marker analytical",
        marks=15,
        difficulty="RBI-level difficult",
        expected_points=["Framework", "Transmission", "Limitations"],
        examiner_focus=["Structure", "Accuracy"],
        suggested_time_minutes=20,
        suggested_word_range="450-600 words",
    )


def sample_evaluation() -> EvaluationResult:
    return EvaluationResult(
        total_score=10.5,
        max_score=15,
        performance_band="good",
        summary="A structured but incomplete answer.",
        section_scores=[SectionScore(name="Accuracy", score=7, max_score=10, feedback="Mostly accurate")],
        strengths=["Clear introduction"],
        weaknesses=["Limited examples"],
        improvement_spans=[
            ImprovementSpan(
                exact_text="inflation is bad",
                start_index=0,
                end_index=15,
                issue_type="vagueness",
                severity="medium",
                problem="Too vague",
                suggestion="Explain transmission",
                rewrite="Inflation affects purchasing power and growth.",
            )
        ],
        missing_elements=["Current inflation data"],
        examiner_tips=["Use a way forward"],
        model_answer="Model answer",
        improved_answer="Improved answer",
    )


def test_repository_round_trip(tmp_path):
    repo = Repository(tmp_path / "test.db")
    question_id = repo.save_question(sample_question(), is_daily=True, generation_date="2026-01-01")
    assert repo.get_daily_question("2026-01-01", "RBI Grade B", "Economic and Social Issues") is not None
    assert repo.get_daily_question("2026-01-01", "RBI Grade B", "Finance and Management") is None
    attempt_id = repo.create_attempt(question_id, "timed")
    repo.submit_attempt(attempt_id, "inflation is bad but policy can help", 1200)
    evaluation_id = repo.save_evaluation(attempt_id, sample_evaluation(), "test-model")
    assert evaluation_id > 0

    evaluation = repo.get_evaluation_for_attempt(attempt_id)
    assert evaluation is not None
    assert evaluation["total_score"] == 10.5
    assert len(evaluation["spans"]) == 1
    summaries = repo.list_attempt_summaries()
    assert len(summaries) == 1
    assert summaries[0]["performance_band"] == "good"
    stats = repo.progress_stats()
    assert stats["evaluated_attempts"] == 1
    assert stats["average_percent"] == 70.0

from rbi_descriptive_coach.agents.workflows import EvaluationWorkflow, QuestionGenerationWorkflow
from rbi_descriptive_coach.models import (
    EvaluationContext,
    EvaluationResult,
    GeneratedQuestion,
    ImprovementSpan,
    QuestionRequest,
    SectionScore,
)
from rbi_descriptive_coach.services.gemini import GeminiClientFactory


class FakeChain:
    def __init__(self, value):
        self.value = value

    def invoke(self, _input):
        return self.value


def factory():
    return GeminiClientFactory("dummy", "gemini-2.5-flash")


def sample_question() -> GeneratedQuestion:
    return GeneratedQuestion(
        question="Discuss the implications of digital banking for financial inclusion in India.",
        paper="Economic and Social Issues",
        topic="Financial inclusion",
        question_type="15-marker analytical",
        marks=15,
        difficulty="Moderate",
        expected_points=["Access", "Usage", "Risks", "Way forward"],
        examiner_focus=["Structure", "Current examples"],
        suggested_time_minutes=20,
        suggested_word_range="450-600 words",
    )


def test_question_workflow_normalizes_metadata():
    workflow = QuestionGenerationWorkflow(factory())
    workflow.chain = FakeChain(sample_question())
    request = QuestionRequest(
        paper="Economic and Social Issues",
        topic="Financial inclusion",
        question_type="15-marker analytical",
        marks=15,
        difficulty="Moderate",
    )
    result = workflow.generate(request)
    assert result.marks == 15
    assert len(result.expected_points) >= 3


def test_evaluation_workflow_scales_score_and_aligns_spans():
    workflow = EvaluationWorkflow(factory())
    answer = "Digital banking improves access. It is good for inclusion. However risks remain."
    evaluation = EvaluationResult(
        total_score=80,
        max_score=100,
        performance_band="",
        summary="Good but incomplete.",
        section_scores=[
            SectionScore(name="Relevance", score=16, max_score=20, feedback="Relevant"),
            SectionScore(name="Accuracy", score=16, max_score=20, feedback="Accurate"),
            SectionScore(name="Analysis", score=16, max_score=20, feedback="Needs depth"),
        ],
        strengths=["Relevant"],
        weaknesses=["Vague in places"],
        improvement_spans=[
            ImprovementSpan(
                exact_text="It is good for inclusion.",
                issue_type="vagueness",
                severity="medium",
                problem="Vague",
                suggestion="Explain mechanisms",
                rewrite="It expands inclusion through low-cost digital access.",
            )
        ],
        missing_elements=[],
        examiner_tips=[],
        model_answer="Model",
        improved_answer="Improved",
    )
    workflow.chain = FakeChain(evaluation)
    context = EvaluationContext(question=sample_question(), answer_text=answer)
    result = workflow.evaluate(context)
    assert result.total_score == 12
    assert result.max_score == 15
    assert result.improvement_spans[0].start_index == answer.index("It is good")

from rbi_descriptive_coach.models import ImprovementSpan
from rbi_descriptive_coach.services.highlighting import align_improvement_spans


def span(text: str) -> ImprovementSpan:
    return ImprovementSpan(
        exact_text=text,
        issue_type="analysis",
        severity="medium",
        problem="problem",
        suggestion="suggestion",
    )


def test_exact_span_alignment():
    answer = "Introduction. Monetary policy controls inflation. Conclusion."
    result = align_improvement_spans(answer, [span("Monetary policy controls inflation")])[0]
    assert result.start_index == answer.index("Monetary")
    assert result.end_index == answer.index("inflation") + len("inflation")


def test_case_and_whitespace_flexible_alignment():
    answer = "The policy\n\nrequires careful   implementation today."
    result = align_improvement_spans(answer, [span("requires careful implementation")])[0]
    assert result.start_index is not None
    assert answer[result.start_index:result.end_index].lower().startswith("requires careful")


def test_unmatched_span_is_retained_without_indexes():
    result = align_improvement_spans("short answer", [span("missing text")])[0]
    assert result.start_index is None
    assert result.end_index is None

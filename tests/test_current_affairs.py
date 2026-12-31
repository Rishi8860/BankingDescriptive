import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys

import pytest
from PySide6.QtWidgets import QApplication

from rbi_descriptive_coach.agents.workflows import CurrentAffairsMCQWorkflow
from rbi_descriptive_coach.models import MCQGenerationBatch, MCQQuestion
from rbi_descriptive_coach.services.current_affairs import align_excerpt_to_source, question_fingerprint
from rbi_descriptive_coach.services.gemini import GeminiClientFactory
from rbi_descriptive_coach.services import pdf_text
from rbi_descriptive_coach.storage.repository import Repository
from rbi_descriptive_coach.ui.current_affairs_page import CurrentAffairsPage


def sample_mcq(question="Which organization released the report?") -> MCQQuestion:
    return MCQQuestion(
        question=question,
        options=["RBI", "SEBI", "NABARD", "IMF"],
        correct_option="A",
        explanation="The excerpt says RBI released the report.",
        source_excerpt="The Reserve Bank of India released the report on financial stability.",
        source_page=2,
        topic="Reports",
        difficulty="Moderate",
    )


def test_mcq_repository_round_trip(tmp_path):
    repo = Repository(tmp_path / "ca.db")
    document_id, inserted = repo.save_ca_document_with_mcqs(
        month_label="December 2025",
        file_name="ca.pdf",
        file_hash="hash-1",
        extracted_chars=500,
        page_count=2,
        questions=[sample_mcq(), sample_mcq()],
    )
    assert document_id == 1
    assert inserted == 1  # duplicate fingerprint is ignored
    assert repo.count_mcq_questions(document_id) == 1

    questions = repo.get_random_mcq_questions(document_id, 10)
    assert len(questions) == 1
    attempt_id = repo.create_mcq_attempt(document_id, 1)
    assert repo.save_mcq_answer(attempt_id, questions[0]["id"], "A", "A") is True
    result = repo.complete_mcq_attempt(attempt_id)
    assert result["correct_count"] == 1
    assert result["score_percent"] == 100.0
    stats = repo.mcq_progress_stats()
    assert stats["completed_quizzes"] == 1
    assert stats["total_questions"] == 1


def test_mcq_workflow_validates_and_deduplicates():
    workflow = CurrentAffairsMCQWorkflow(GeminiClientFactory("dummy", "test-model"))
    duplicate = sample_mcq()
    batch = MCQGenerationBatch(questions=[duplicate, sample_mcq(), sample_mcq("Who released the report?")])

    class FakeChain:
        def invoke(self, _input):
            return batch

    workflow.chain = FakeChain()
    chunks = [{"text": "[Page 2] The Reserve Bank of India released the report on financial stability.", "pages": [2]}]
    questions = workflow.generate("December 2025", chunks)
    assert len(questions) == 2
    assert len({question_fingerprint(q.question) for q in questions}) == 2


def test_current_affairs_page_quiz_flow(tmp_path):
    app = QApplication.instance() or QApplication(sys.argv)
    repo = Repository(tmp_path / "ui-ca.db")
    document_id, _ = repo.save_ca_document_with_mcqs(
        month_label="December 2025",
        file_name="ca.pdf",
        file_hash="hash-ui",
        extracted_chars=500,
        page_count=2,
        questions=[sample_mcq()],
    )
    page = CurrentAffairsPage(repo)
    page.refresh()
    assert page.documents_table.rowCount() == 1
    page.quiz_size_spin.setValue(5)
    page.start_quiz()
    assert page.attempt_id is not None
    assert page.quiz_progress_label.text() == "Question 1 of 1"
    # Select option A and submit.
    page._answer_buttons[0].setChecked(True)
    page.submit_answer()
    assert "Correct" in page.feedback_box.toPlainText()
    assert "Source" in page.feedback_box.toPlainText()
    page.finish_quiz()
    assert repo.mcq_progress_stats()["completed_quizzes"] == 1



def test_source_excerpt_alignment_tolerates_punctuation_changes():
    source = "[Page 2] The Reserve Bank of India released the report on financial stability in December."
    aligned = align_excerpt_to_source(
        "The Reserve Bank of India, released the report on financial stability",
        source,
    )
    assert aligned is not None
    exact, page = aligned
    assert exact in source
    assert page == 2


def test_pdf_stream_error_explains_how_to_recover(tmp_path, monkeypatch):
    pdf_path = tmp_path / "damaged.pdf"
    pdf_path.write_bytes(b"%PDF-1.7")

    def raise_stream_error(*_args, **_kwargs):
        raise pdf_text.PdfStreamError("Stream has ended unexpectedly")

    monkeypatch.setattr(pdf_text, "PdfReader", raise_stream_error)

    with pytest.raises(ValueError, match="damaged or incomplete data stream") as error:
        pdf_text.extract_pdf_text(pdf_path)
    assert "save/export a fresh copy" in str(error.value)


def test_incremental_save_and_resume_tracking(tmp_path):
    repo = Repository(tmp_path / "ca-inc.db")
    document_id = repo.create_ca_document(
        month_label="November 2026",
        file_name="recitals.pdf",
        file_hash="hash-inc",
        extracted_chars=5000,
        page_count=110,
    )
    # Simulate chunk 0 completing, then interruption before chunk 1.
    inserted = repo.save_mcqs_incremental(document_id, [sample_mcq()], chunk_index=0)
    assert inserted == 1
    assert repo.get_processed_chunk_indexes(document_id) == {0}
    doc = repo.get_ca_document_by_hash("hash-inc")
    assert doc["status"] == "generating"  # not yet complete -> resumable

    # Resume: chunk 1 completes, no failures -> mark ready.
    inserted2 = repo.save_mcqs_incremental(document_id, [sample_mcq("Who launched the mission?")], chunk_index=1)
    assert inserted2 == 1
    repo.set_ca_document_status(document_id, "ready")
    assert repo.get_processed_chunk_indexes(document_id) == {0, 1}
    assert repo.count_mcq_questions(document_id) == 2
    assert repo.get_ca_document_by_hash("hash-inc")["status"] == "ready"

    # Re-saving the same chunk's question is deduplicated by fingerprint.
    assert repo.save_mcqs_incremental(document_id, [sample_mcq()], chunk_index=0) == 0
    assert repo.count_mcq_questions(document_id) == 2

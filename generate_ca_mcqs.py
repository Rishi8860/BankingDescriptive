"""Standalone crash-proof current-affairs MCQ generator.

Runs outside the UI so generation survives app restarts. Saves questions
incrementally after every chunk and resumes interrupted runs automatically.

Usage: python generate_ca_mcqs.py "<pdf path>" "<month label>"
"""
from __future__ import annotations

import sys
import time

from rbi_descriptive_coach.agents.workflows import GeminiCoachService
from rbi_descriptive_coach.config import DEFAULT_MODEL
from rbi_descriptive_coach.services.current_affairs import extract_and_prepare
from rbi_descriptive_coach.services.keyring_service import ApiKeyStore
from rbi_descriptive_coach.storage.repository import Repository


def main() -> int:
    pdf_path = sys.argv[1]
    month_label = sys.argv[2] if len(sys.argv) > 2 else "November 2026"

    key = ApiKeyStore().get()
    if not key:
        print("ERROR: no Gemini API key in keyring", flush=True)
        return 1

    repo = Repository()
    model = repo.get_setting("gemini_model", DEFAULT_MODEL) or DEFAULT_MODEL
    print(f"Extracting PDF text: {pdf_path}", flush=True)
    extraction, chunks = extract_and_prepare(pdf_path)
    total_chunks = len(chunks)
    print(f"PDF ready: {extraction.page_count} pages -> {total_chunks} chunks", flush=True)

    file_name = pdf_path.replace("\\", "/").split("/")[-1]
    existing = repo.get_ca_document_by_hash(extraction.file_hash)
    if existing and existing.get("status") == "ready" and repo.count_mcq_questions(int(existing["id"])) > 0:
        print(f"ALREADY DONE: {repo.count_mcq_questions(int(existing['id']))} questions already stored", flush=True)
        return 0

    if existing:
        document_id = int(existing["id"])
        done_chunks = repo.get_processed_chunk_indexes(document_id)
        print(f"RESUMING: {len(done_chunks)} chunks already processed", flush=True)
    else:
        document_id = repo.create_ca_document(
            month_label=month_label,
            file_name=file_name,
            file_hash=extraction.file_hash,
            extracted_chars=len(extraction.full_text),
            page_count=extraction.page_count,
        )
        done_chunks = set()

    try:
        from rbi_descriptive_coach.services.current_affairs import archive_pdf

        if not (existing and existing.get("stored_file_path")):
            repo.set_ca_document_file_path(document_id, archive_pdf(pdf_path, extraction.file_hash))
    except Exception:
        pass

    service = GeminiCoachService(key, model)
    failed: list[str] = []
    inserted_total = 0
    started = time.time()

    for index, chunk in enumerate(chunks):
        if index in done_chunks:
            print(f"CHUNK {index + 1}/{total_chunks} skipped (already done)", flush=True)
            continue
        try:
            generation = service.generate_current_affairs_mcqs(month_label, [chunk])
            inserted = repo.save_mcqs_incremental(document_id, generation["questions"], index)
            inserted_total += inserted
        except Exception as exc:
            failed.append(f"chunk {index + 1}: {exc}")
        saved = repo.count_mcq_questions(document_id)
        elapsed = int(time.time() - started)
        print(f"CHUNK {index + 1}/{total_chunks} saved_total={saved} new_this_run={inserted_total} failed={len(failed)} elapsed={elapsed}s", flush=True)

    total_saved = repo.count_mcq_questions(document_id)
    if total_saved == 0 and failed:
        print("ERROR: no questions generated. First error: " + failed[0], flush=True)
        return 1
    if not failed:
        repo.set_ca_document_status(document_id, "ready")
        print(f"DONE: {total_saved} questions stored, document marked ready", flush=True)
    else:
        print(f"PARTIAL: {total_saved} questions stored, {len(failed)} chunks failed — rerun this script to resume", flush=True)
        for item in failed[:5]:
            print("FAILED: " + item[:300], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

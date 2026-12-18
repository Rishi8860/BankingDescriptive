from __future__ import annotations

import hashlib
import re
from pathlib import Path

from rbi_descriptive_coach.models import MCQQuestion
from rbi_descriptive_coach.services.pdf_text import extract_pdf_text, normalize_ws


def question_fingerprint(question: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "", question.casefold())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def excerpt_matches(source_excerpt: str, chunk_text: str) -> bool:
    excerpt = normalize_ws(source_excerpt).casefold()
    source = normalize_ws(chunk_text).casefold()
    return bool(excerpt) and excerpt in source


def extract_and_prepare(pdf_path: str | Path):
    extraction = extract_pdf_text(pdf_path)
    from rbi_descriptive_coach.services.pdf_text import chunk_pages

    return extraction, chunk_pages(extraction.pages)


def align_excerpt_to_source(source_excerpt: str, source_text: str) -> tuple[str, int | None] | None:
    """Align an LLM excerpt to exact source text using punctuation-insensitive word matching.

    Returns (exact_source_substring, nearest_page_number) when the excerpt's word
    sequence is found in the source. This keeps citations verifiable even when the
    model slightly changes punctuation or whitespace while copying evidence.
    """
    excerpt_words = re.findall(r"[A-Za-z0-9]+", source_excerpt.casefold())
    if len(excerpt_words) < 3:
        return None
    matches = list(re.finditer(r"[A-Za-z0-9]+", source_text.casefold()))
    source_words = [match.group(0) for match in matches]
    needed = len(excerpt_words)
    if len(source_words) < needed:
        return None
    for index in range(0, len(source_words) - needed + 1):
        if source_words[index:index + needed] == excerpt_words:
            start = matches[index].start()
            end = matches[index + needed - 1].end()
            exact = source_text[start:end].strip()
            prefix = source_text[:start]
            page_matches = re.findall(r"\[Page\s+(\d+)\]", prefix)
            page = int(page_matches[-1]) if page_matches else None
            return exact, page
    return None


def archive_pdf(pdf_path: str | Path, file_hash: str) -> str:
    """Copy an uploaded PDF into the app's data directory, named by content hash.

    Archiving by hash means re-uploading the same file never duplicates storage,
    and every generated MCQ can later be traced back to its exact source file.
    """
    from rbi_descriptive_coach.config import ca_pdfs_dir

    destination = ca_pdfs_dir() / f"{file_hash}.pdf"
    if not destination.exists():
        import shutil

        shutil.copy2(pdf_path, destination)
    return str(destination)

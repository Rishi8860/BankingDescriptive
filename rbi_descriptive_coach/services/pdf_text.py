from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfStreamError


@dataclass
class PdfPageText:
    page_number: int
    text: str


@dataclass
class PdfExtraction:
    file_hash: str
    page_count: int
    pages: list[PdfPageText]

    @property
    def full_text(self) -> str:
        return "\n\n".join(f"[Page {page.page_number}]\n{page.text}" for page in self.pages)


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_pdf_text(path: str | Path) -> PdfExtraction:
    pdf_path = Path(path)
    data = pdf_path.read_bytes()
    try:
        reader = PdfReader(BytesIO(data), strict=False)
    except PdfStreamError as exc:
        raise ValueError(
            "This PDF contains a damaged or incomplete data stream. "
            "Re-download it or open it in a PDF reader and save/export a fresh copy, then try again."
        ) from exc
    pages: list[PdfPageText] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except PdfStreamError as exc:
            raise ValueError(
                f"Could not read the data stream on PDF page {index}. "
                "The file may be damaged; save/export a fresh copy and try again."
            ) from exc
        text = normalize_ws(text)
        if text:
            pages.append(PdfPageText(page_number=index, text=text))
    if not pages:
        raise ValueError("No readable text could be extracted. Use a text-based PDF, not a scanned image PDF.")
    return PdfExtraction(
        file_hash=hashlib.sha256(data).hexdigest(),
        page_count=len(reader.pages),
        pages=pages,
    )


def chunk_pages(pages: list[PdfPageText], max_chars: int = 6500) -> list[dict[str, object]]:
    """Create overlapping page-aware chunks small enough for reliable structured generation."""
    chunks: list[dict[str, object]] = []
    current: list[str] = []
    current_pages: set[int] = set()
    current_len = 0

    def flush() -> None:
        nonlocal current, current_pages, current_len
        if current:
            chunks.append({
                "text": "\n".join(current),
                "pages": sorted(current_pages),
            })
        current = []
        current_pages = set()
        current_len = 0

    for page in pages:
        # Split oversized pages into smaller pieces while retaining page labels.
        pieces = [page.text[i:i + max_chars] for i in range(0, len(page.text), max_chars)] or [""]
        for piece in pieces:
            if not piece.strip():
                continue
            block = f"[Page {page.page_number}] {piece.strip()}"
            if current_len + len(block) > max_chars and current:
                flush()
            current.append(block)
            current_pages.add(page.page_number)
            current_len += len(block)
    flush()
    return chunks

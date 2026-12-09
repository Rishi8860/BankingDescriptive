from __future__ import annotations

import re
from dataclasses import dataclass

from rbi_descriptive_coach.models import ImprovementSpan


@dataclass
class Match:
    start: int
    end: int


def _overlaps(start: int, end: int, used: list[Match]) -> bool:
    return any(start < item.end and end > item.start for item in used)


def _find_whitespace_flexible(answer: str, needle: str) -> Match | None:
    parts = re.split(r"\s+", needle.strip())
    if not parts or not parts[0]:
        return None
    pattern = r"\s+".join(re.escape(part) for part in parts)
    match = re.search(pattern, answer, flags=re.IGNORECASE)
    if not match:
        return None
    return Match(match.start(), match.end())


def align_improvement_spans(answer: str, spans: list[ImprovementSpan]) -> list[ImprovementSpan]:
    """Attach answer offsets to model-reported spans.

    The LLM is instructed to quote exactly, but real responses occasionally alter
    whitespace or capitalization. This function uses exact, case-insensitive,
    then whitespace-flexible matching. Unmatched spans remain unhighlighted but
    are still shown in the feedback panel.
    """
    aligned: list[ImprovementSpan] = []
    used: list[Match] = []

    for span in spans:
        text = span.exact_text.strip()
        start = end = None
        if text:
            candidates: list[Match] = []
            pos = answer.find(text)
            if pos >= 0:
                candidates.append(Match(pos, pos + len(text)))
            lower_pos = answer.casefold().find(text.casefold())
            if lower_pos >= 0:
                candidates.append(Match(lower_pos, lower_pos + len(text)))
            flexible = _find_whitespace_flexible(answer, text)
            if flexible:
                candidates.append(flexible)

            for candidate in candidates:
                if not _overlaps(candidate.start, candidate.end, used):
                    start, end = candidate.start, candidate.end
                    used.append(candidate)
                    break

        updated = span.model_copy(update={"exact_text": text, "start_index": start, "end_index": end})
        aligned.append(updated)

    return aligned

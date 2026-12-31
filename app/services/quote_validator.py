"""Deterministic quote verification and character-offset computation.

Never trusts offsets returned by an LLM. Every accepted quote is guaranteed to satisfy:
    raw_text[start_offset:end_offset] == quote_text
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class MatchedQuote:
    quote_text: str
    start_offset: int
    end_offset: int
    role: str = "primary"


@dataclass(frozen=True)
class FindingValidationResult:
    validation_status: str  # "accepted" | "rejected"
    rejection_reason: str | None
    matched_quotes: list[MatchedQuote]


@dataclass(frozen=True)
class HighlightSegment:
    text: str
    highlighted: bool


def locate_verbatim_quote(
    raw_text: str,
    candidate_quote: str,
    *,
    role: str = "primary",
    exclude_spans: set[tuple[int, int]] | None = None,
) -> MatchedQuote | None:
    """Find candidate_quote word for word inside raw_text and return exact offsets.

    1. Attempts exact literal substring match first.
    2. Falls back strictly to identical wording/punctuation where only whitespace runs differ
       (e.g., line-wrap differences from pasting). Always returns the exact slice from raw_text.
    """
    cleaned = candidate_quote.strip()
    if not cleaned:
        return None
    excluded = exclude_spans or set()

    # Exact literal substring search (skipping already-used spans if possible).
    search_pos = 0
    first_match: MatchedQuote | None = None
    while True:
        idx = raw_text.find(cleaned, search_pos)
        if idx == -1:
            break
        end = idx + len(cleaned)
        match = MatchedQuote(
            quote_text=raw_text[idx:end], start_offset=idx, end_offset=end, role=role
        )
        if (idx, end) not in excluded:
            return match
        if first_match is None:
            first_match = match
        search_pos = idx + 1

    # Fallback: exact token/punctuation sequence with flexible whitespace runs only.
    tokens = cleaned.split()
    if len(tokens) >= 2:
        pattern = r"\s+".join(re.escape(tok) for tok in tokens)
        for regex_match in re.finditer(pattern, raw_text):
            start, end = regex_match.start(), regex_match.end()
            match = MatchedQuote(
                quote_text=raw_text[start:end],
                start_offset=start,
                end_offset=end,
                role=role,
            )
            if (start, end) not in excluded:
                return match
            if first_match is None:
                first_match = match

    return first_match


def validate_finding_quotes(
    *,
    raw_text: str,
    kind: str,
    certainty: str,
    candidate_quotes: list[str],
) -> FindingValidationResult:
    """Enforce section 2 quote rules on a finding candidate."""
    non_empty = [q.strip() for q in candidate_quotes if q and q.strip()]

    if certainty == "missing":
        if non_empty:
            return FindingValidationResult(
                validation_status="rejected",
                rejection_reason="missing_finding_must_not_have_quote",
                matched_quotes=[],
            )
        return FindingValidationResult(
            validation_status="accepted",
            rejection_reason=None,
            matched_quotes=[],
        )

    # Confirmed and Unclear findings must quote text that exists verbatim.
    if not non_empty:
        return FindingValidationResult(
            validation_status="rejected",
            rejection_reason="missing_required_quote",
            matched_quotes=[],
        )

    if kind == "contradiction":
        if len(non_empty) < 2:
            return FindingValidationResult(
                validation_status="rejected",
                rejection_reason="contradiction_requires_two_quotes",
                matched_quotes=[],
            )
        first = locate_verbatim_quote(raw_text, non_empty[0], role="contradicting_a")
        if first is None:
            return FindingValidationResult(
                validation_status="rejected",
                rejection_reason="contradiction_quote_a_not_found",
                matched_quotes=[],
            )
        second = locate_verbatim_quote(
            raw_text,
            non_empty[1],
            role="contradicting_b",
            exclude_spans={(first.start_offset, first.end_offset)},
        )
        if second is None:
            return FindingValidationResult(
                validation_status="rejected",
                rejection_reason="contradiction_quote_b_not_found",
                matched_quotes=[],
            )
        if (first.start_offset, first.end_offset) == (second.start_offset, second.end_offset):
            return FindingValidationResult(
                validation_status="rejected",
                rejection_reason="contradiction_quotes_must_be_distinct",
                matched_quotes=[],
            )
        return FindingValidationResult(
            validation_status="accepted",
            rejection_reason=None,
            matched_quotes=[first, second],
        )

    matched = locate_verbatim_quote(raw_text, non_empty[0], role="primary")
    if matched is None:
        return FindingValidationResult(
            validation_status="rejected",
            rejection_reason="quote_not_found_in_request",
            matched_quotes=[],
        )
    return FindingValidationResult(
        validation_status="accepted",
        rejection_reason=None,
        matched_quotes=[matched],
    )


def build_highlighted_segments(
    raw_text: str,
    spans: list[tuple[int, int]],
) -> list[HighlightSegment]:
    """Split raw_text into safe escaped plain/highlighted segments without raw HTML injection."""
    if not raw_text:
        return []
    valid = sorted(
        (max(0, start), min(len(raw_text), end))
        for start, end in spans
        if 0 <= start < end <= len(raw_text)
    )
    if not valid:
        return [HighlightSegment(text=raw_text, highlighted=False)]

    # Merge overlapping spans deterministically.
    merged: list[tuple[int, int]] = []
    for start, end in valid:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    segments: list[HighlightSegment] = []
    cursor = 0
    for start, end in merged:
        if start > cursor:
            segments.append(HighlightSegment(text=raw_text[cursor:start], highlighted=False))
        segments.append(HighlightSegment(text=raw_text[start:end], highlighted=True))
        cursor = end
    if cursor < len(raw_text):
        segments.append(HighlightSegment(text=raw_text[cursor:], highlighted=False))
    return segments

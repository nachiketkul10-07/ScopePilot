"""Unit tests for deterministic quote verification and character offsets."""

from __future__ import annotations

from app.services.quote_validator import (
    build_highlighted_segments,
    locate_verbatim_quote,
    validate_finding_quotes,
)


def test_exact_quote_offsets_computed_in_code() -> None:
    raw = "We want customers to order custom cakes online and pick them up on Fridays."
    quote = "order custom cakes online"
    result = validate_finding_quotes(
        raw_text=raw,
        kind="feature",
        certainty="confirmed",
        candidate_quotes=[quote],
    )
    assert result.validation_status == "accepted"
    assert result.rejection_reason is None
    assert len(result.matched_quotes) == 1
    m = result.matched_quotes[0]
    assert raw[m.start_offset : m.end_offset] == m.quote_text == quote


def test_whitespace_wrapped_verbatim_quote_maps_to_exact_raw_slice() -> None:
    raw = "Clients can order\ncustom   cakes online for Friday pickup."
    matched = locate_verbatim_quote(raw, "order custom cakes online")
    assert matched is not None
    assert matched.quote_text == "order\ncustom   cakes online"
    assert raw[matched.start_offset : matched.end_offset] == matched.quote_text


def test_invented_or_paraphrased_quote_rejected() -> None:
    raw = "We want customers to order custom cakes online."
    res = validate_finding_quotes(
        raw_text=raw,
        kind="feature",
        certainty="confirmed",
        candidate_quotes=["customers can purchase bespoke pastries online"],
    )
    assert res.validation_status == "rejected"
    assert res.rejection_reason == "quote_not_found_in_request"
    assert res.matched_quotes == []


def test_missing_finding_must_have_no_quote() -> None:
    raw = "Build a bakery site with cake ordering."
    rejected = validate_finding_quotes(
        raw_text=raw,
        kind="missing_info",
        certainty="missing",
        candidate_quotes=["cake ordering"],
    )
    assert rejected.validation_status == "rejected"
    assert rejected.rejection_reason == "missing_finding_must_not_have_quote"

    accepted = validate_finding_quotes(
        raw_text=raw,
        kind="missing_info",
        certainty="missing",
        candidate_quotes=[],
    )
    assert accepted.validation_status == "accepted"
    assert accepted.matched_quotes == []


def test_confirmed_and_unclear_require_quote() -> None:
    raw = "Simple site."
    for certainty in ("confirmed", "unclear"):
        res = validate_finding_quotes(
            raw_text=raw,
            kind="feature",
            certainty=certainty,
            candidate_quotes=["   "],
        )
        assert res.validation_status == "rejected"
        assert res.rejection_reason == "missing_required_quote"


def test_contradiction_requires_two_distinct_verbatim_quotes() -> None:
    raw = "Delivery is free for all orders. Customers must pay for shipping."
    one_quote = validate_finding_quotes(
        raw_text=raw,
        kind="contradiction",
        certainty="unclear",
        candidate_quotes=["Delivery is free for all orders."],
    )
    assert one_quote.validation_status == "rejected"
    assert one_quote.rejection_reason == "contradiction_requires_two_quotes"

    same_twice = validate_finding_quotes(
        raw_text=raw,
        kind="contradiction",
        certainty="unclear",
        candidate_quotes=["Delivery is free", "Delivery is free"],
    )
    assert same_twice.validation_status == "rejected"
    assert same_twice.rejection_reason == "contradiction_quotes_must_be_distinct"

    both_valid = validate_finding_quotes(
        raw_text=raw,
        kind="contradiction",
        certainty="unclear",
        candidate_quotes=["Delivery is free for all orders.", "Customers must pay for shipping."],
    )
    assert both_valid.validation_status == "accepted"
    assert [q.role for q in both_valid.matched_quotes] == ["contradicting_a", "contradicting_b"]


def test_build_highlighted_segments_merges_overlaps() -> None:
    raw = "abcdefg"
    segments = build_highlighted_segments(raw, [(1, 4), (3, 5)])
    assert [(s.text, s.highlighted) for s in segments] == [
        ("a", False),
        ("bcde", True),
        ("fg", False),
    ]

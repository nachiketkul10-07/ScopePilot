
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.llm import adapter
from app.rules.scope_diff import compare_message_to_baseline
from app.rules.span_validator import validate_span


DATASET = json.loads(
    Path(__file__).with_name("requests.json").read_text(
        encoding="utf-8"
    )
)

LABEL_MAP = {
    "ambiguous": "unclear",
}

BASELINE = {
    "confirmed_requirements": [
        {"statement": "Users can create accounts"},
        {"statement": "Product catalogue feature"},
        {"statement": "Home delivery support"},
    ]
}


@pytest.fixture(scope="module", autouse=True)
def disable_external_api():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(
        adapter,
        "get_settings",
        lambda: SimpleNamespace(
            llm_api_key="",
            llm_provider="none",
        ),
    )
    yield
    monkeypatch.undo()


def evaluate_case(case):
    text = case["request"]

    expected = {
        LABEL_MAP.get(label, label)
        for label in case["expected"]
    }

    if case["category"] in {
        "scope_addition",
        "scope_removal",
    }:
        results = compare_message_to_baseline(
            text, BASELINE
        )

        actual = {
            item["kind"]
            for item in results
            if item["kind"] != "unchanged"
        }

        spans = [
            item["evidence"]
            for item in results
            if item.get("evidence", {}).get("quote")
        ]

        engine = "deterministic-scope-diff"

    else:
        results, engine = adapter.extract_findings(
            text, profile="general"
        )

        actual = {
            item["status"]
            for item in results
            if not item.get("contradiction")
        }

        if any(
            item.get("contradiction")
            for item in results
        ):
            actual.add("contradiction")

        spans = [
            span
            for item in results
            for span in item.get("spans", [])
        ]

    invalid_spans = [
        span for span in spans
        if not validate_span(
            text,
            span["start_pos"],
            span["end_pos"],
            span["quote"],
        )
        or not span.get("is_valid", False)
    ]

    missing_labels = expected - actual
    unexpected_labels = actual - expected

    return {
        "id": case["id"],
        "category": case["category"],
        "engine": engine,
        "expected": sorted(expected),
        "actual": sorted(actual),
        "missing_labels": sorted(missing_labels),
        "unexpected_labels": sorted(unexpected_labels),
        "passed": expected == actual,
        "span_count": len(spans),
        "invalid_spans": len(invalid_spans),
    }


@pytest.fixture(scope="module")
def evaluation_results(disable_external_api):
    return [evaluate_case(case) for case in DATASET]


def test_dataset_integrity():
    assert len(DATASET) == 25
    assert len({case["id"] for case in DATASET}) == 25


def test_evaluation_report(evaluation_results):
    total = len(evaluation_results)

    passed = sum(
        row["passed"] for row in evaluation_results
    )

    coverage = sum(
        not row["missing_labels"]
        for row in evaluation_results
    )

    false_alert_cases = sum(
        bool(row["unexpected_labels"])
        for row in evaluation_results
    )

    span_count = sum(
        row["span_count"]
        for row in evaluation_results
    )

    invalid_count = sum(
        row["invalid_spans"]
        for row in evaluation_results
    )

    contradictions = [
        row for row in evaluation_results
        if row["category"] == "contradiction"
    ]

    contradiction_hits = sum(
        "contradiction" in row["actual"]
        for row in contradictions
    )

    scope_cases = [
        row for row in evaluation_results
        if row["category"] in {
            "scope_addition", "scope_removal"
        }
    ]

    scope_hits = sum(
        row["passed"] for row in scope_cases
    )

    print("\n" + "=" * 65)
    print("SCOPEPILOT EVALUATION REPORT")
    print("Mode: Deterministic | External API disabled")
    print("=" * 65)

    for row in evaluation_results:
        status = "PASS" if row["passed"] else "FAIL"

        print(
            f"{row['id']} | {status} | "
            f"Expected: {row['expected']} | "
            f"Actual: {row['actual']}"
        )

    print("\n--- METRICS ---")
    print(f"Total requests: {total}")
    print(f"Exact matches: {passed}/{total}")
    print(f"Exact-match accuracy: {passed / total:.2%}")
    print(f"Expected-label coverage: {coverage / total:.2%}")

    print(
        f"Unexpected-label case rate: "
        f"{false_alert_cases / total:.2%}"
    )

    print(
        f"Contradiction detection: "
        f"{contradiction_hits}/{len(contradictions)}"
    )

    print(
        f"Scope-change accuracy: "
        f"{scope_hits}/{len(scope_cases)}"
    )

    print(f"Evidence spans checked: {span_count}")
    print(f"Invalid evidence spans: {invalid_count}")

    if span_count:
        print(
            f"Evidence-span validity: "
            f"{(span_count - invalid_count) / span_count:.2%}"
        )
    else:
        print("Evidence-span validity: N/A")

    print("=" * 65)

    assert len(evaluation_results) == 25
    assert invalid_count == 0


@pytest.mark.parametrize(
    "case",
    DATASET,
    ids=[case["id"] for case in DATASET],
)
def test_request_classification(case, evaluation_results):
    result = next(
        row for row in evaluation_results
        if row["id"] == case["id"]
    )

    assert result["passed"], (
        f"{result['id']}: "
        f"expected={result['expected']}, "
        f"actual={result['actual']}"
    )


def test_missing_findings_have_no_quotes():
    for case in DATASET:
        findings, _ = adapter.extract_findings(
            case["request"], profile="general"
        )

        for finding in findings:
            if finding["status"] == "missing":
                assert not finding.get("spans")
                assert not finding.get("quote")


def test_fabricated_quote_rejected():
    source = "Users must create an account."

    raw = [{
        "type": "feature",
        "status": "confirmed",
        "statement": "Biometric authentication",
        "exact_quote": "Users must scan fingerprints.",
    }]

    findings = adapter._normalize_and_validate(
        source, raw, basis="ai"
    )

    assert len(findings) == 1
    assert findings[0]["status"] == "unclear"
    assert findings[0]["spans"] == []


def test_missing_quote_discarded():
    raw = [{
        "type": "feature",
        "status": "missing",
        "statement": "Payment provider",
        "exact_quote": "Fabricated payment requirement",
    }]

    findings = adapter._normalize_and_validate(
        "Integrate payments.", raw, basis="ai"
    )

    assert findings[0]["status"] == "missing"
    assert findings[0]["spans"] == []


def test_llm_failure_fallback(monkeypatch):
    monkeypatch.setattr(
        adapter,
        "get_settings",
        lambda: SimpleNamespace(
            llm_api_key="test-only",
            llm_provider="test-provider",
        ),
    )

    def simulated_failure(*args, **kwargs):
        raise RuntimeError("Simulated provider failure")

    monkeypatch.setattr(
        adapter,
        "_call_openai_compatible",
        simulated_failure,
    )

    findings, engine = adapter.extract_findings(
        "Users must create an account.",
        profile="general",
    )

    assert engine == "deterministic-rules-v1"
    assert findings

"""Tests for BriefReady doc guard modules: severity/confidence, WDE, and Technical Specificity."""

from __future__ import annotations

from app.services.severity import assess_finding
from app.services.technical_specificity import evaluate_technical_specificity
from app.services.wde import WDEVariable, evaluate_workflow_divergence


def test_severity_and_confidence_remain_separate() -> None:
    # Contradiction with valid quote -> HIGH severity, HIGH confidence.
    contradiction = assess_finding(
        certainty="unclear",
        kind="constraint",
        has_valid_quote=True,
        is_contradiction=True,
    )
    assert contradiction.severity == "high"
    assert contradiction.confidence == "high"
    assert contradiction.low_priority_candidate is False

    # Missing info has no source quote -> MEDIUM severity, MEDIUM confidence.
    missing = assess_finding(
        certainty="missing",
        kind="feature",
        has_valid_quote=False,
    )
    assert missing.severity == "medium"
    assert missing.confidence == "medium"

    # Confirmed item with valid quote -> LOW severity (no conflict), HIGH confidence.
    confirmed = assess_finding(
        certainty="confirmed",
        kind="objective",
        has_valid_quote=True,
    )
    assert confirmed.severity == "low"
    assert confirmed.confidence == "high"
    assert confirmed.low_priority_candidate is False

    # Unverified low-impact observation goes to collapsed queue.
    unverified = assess_finding(
        certainty="unclear",
        kind="note",
        has_valid_quote=False,
    )
    assert unverified.severity == "low"
    assert unverified.confidence == "low"
    assert unverified.low_priority_candidate is True


def test_technical_specificity_gate() -> None:
    # Named without parameters -> underspecified, never claimed compliant.
    res = evaluate_technical_specificity("Users should sign in with OAuth.")
    assert len(res) == 1
    assert res[0].term == "OAuth"
    assert res[0].state == "underspecified"
    assert len(res[0].missing_details) >= 1

    # Named with multiple parameters but no curated reference -> not_verified.
    res2 = evaluate_technical_specificity(
        "Use Stripe with webhook events and automated refund handling."
    )
    stripe = next(r for r in res2 if r.term == "Stripe")
    assert stripe.state == "not_verified"
    webhook = next(r for r in res2 if r.term == "REST/Webhook API")
    assert webhook.state == "underspecified"

    # Explicitly validated by human/specialist review -> technically_validated.
    res3 = evaluate_technical_specificity(
        "Support GDPR compliance.",
        human_validated_terms={"GDPR"},
    )
    assert len(res3) == 1
    assert res3[0].state == "technically_validated"


def test_wde_intersection_and_pruning() -> None:
    vars_open = [
        WDEVariable(
            key="payment_timing",
            options=("on_submit", "after_approval"),
            artifacts_by_option={
                "on_submit": ("Direct checkout capture", "Instant receipt"),
                "after_approval": ("Approval queue", "Payment link email"),
            },
        ),
        WDEVariable(
            key="fulfillment",
            options=("pickup", "delivery"),
            artifacts_by_option={
                "pickup": ("Pickup slot picker",),
                "delivery": ("Pickup slot picker", "Delivery zone check"),
            },
        ),
    ]
    r1 = evaluate_workflow_divergence(vars_open, base_artifacts=("Product catalogue",))
    assert r1.abstained is False
    assert r1.total_combinations == 4
    # Common to ALL 4 valid workflows
    assert "Product catalogue" in r1.safe_core
    assert "Pickup slot picker" in r1.safe_core
    # Conditional work differs across workflows
    assert "Approval queue" in r1.conditional_artifacts
    assert "Delivery zone check" in r1.conditional_artifacts

    # Binding payment_timing prunes 4 -> 2 and moves on_submit artifacts into safe core.
    vars_bound = [
        WDEVariable(
            key="payment_timing",
            options=("on_submit", "after_approval"),
            resolved_value="on_submit",
            artifacts_by_option={
                "on_submit": ("Direct checkout capture", "Instant receipt"),
                "after_approval": ("Approval queue", "Payment link email"),
            },
        ),
        vars_open[1],
    ]
    r2 = evaluate_workflow_divergence(vars_bound, base_artifacts=("Product catalogue",))
    assert r2.total_combinations == 2
    assert "Direct checkout capture" in r2.safe_core
    assert "Approval queue" not in r2.conditional_artifacts


def test_wde_abstains_when_over_cap() -> None:
    many_vars = [
        WDEVariable(key=f"v{i}", options=("a", "b", "c"))
        for i in range(5)  # 3^5 = 243 > cap 64
    ]
    res = evaluate_workflow_divergence(many_vars, cap=64)
    assert res.abstained is True
    assert res.total_combinations == 243
    assert res.valid_workflows == []


def test_adapter_wde_cap_supports_demo_scenario(client) -> None:
    from app.api.v1.frontend_adapter import WORKFLOW_CAP

    assert WORKFLOW_CAP == 64
    req_id = client.get("/api/v1/requests").json()[0]["id"]
    dec_resp = client.get(f"/api/v1/requests/{req_id}/decisions")
    assert dec_resp.status_code == 200
    data = dec_resp.json()
    assert data["workflow_cap"] == 64
    assert data["wde_summary"]["cap"] == 64
    assert data["wde_summary"]["abstained"] is False
    assert data["wde_summary"]["total_combinations"] <= 64
    # Unresolved multi-option decisions must produce genuine conditional artifacts.
    assert len(data["wde_summary"]["conditional_artifacts"]) >= 1

    # Resolving one decision must prune combinations and reduce conditional artifacts.
    open_multi = next(
        d
        for d in data["decisions"]
        if d["review_state"] == "open" and len(d.get("options") or []) >= 2
    )
    chosen_opt = open_multi["options"][0]["key"]
    prev_combos = data["wde_summary"]["total_combinations"]
    prev_cond = len(data["wde_summary"]["conditional_artifacts"])

    upd = client.patch(
        f"/api/v1/decisions/{open_multi['id']}",
        json={
            "action": "answer",
            "answer": chosen_opt,
            "row_version": open_multi["row_version"],
        },
    )
    assert upd.status_code == 200

    after = client.get(f"/api/v1/requests/{req_id}/decisions").json()
    assert after["wde_summary"]["total_combinations"] < prev_combos
    assert len(after["wde_summary"]["conditional_artifacts"]) < prev_cond


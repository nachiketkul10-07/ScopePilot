"""Expectation Match thin slice (Doc Sec 02 Stage 8, Sec 11 P2, Sec 15).

Deterministic, independent two-sided answer comparison rules:
- At most 3 reviewed questions per session.
- Answers remain strictly sealed until BOTH freelancer and client have submitted.
- Never semantically auto-match free-text or "Something else" answers.
- A Match means identical recorded choice keys, NOT proof of shared interpretation.
- Client-link submission is explicitly labelled as NOT identity-verified consent.
- Only exact matching resolution wording approved by both sides becomes `agreed_by_both`.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

MAX_ALIGNMENT_QUESTIONS = 3
UNIVERSAL_NOT_SURE_KEY = "not_sure"
UNIVERSAL_SOMETHING_ELSE_KEY = "something_else"
PROVENANCE_NOTICE = (
    "Client-link submission is not identity-verified consent."
)
MATCH_DISCLAIMER = (
    "Identical recorded choices — not proof of shared interpretation or feasibility."
)

ComparisonState = Literal[
    "pending",
    "match",
    "conflict",
    "needs_review",
    "agreed_by_both",
]


def generate_share_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hex_hash)."""
    raw = secrets.token_urlsafe(24)
    return raw, hash_token(raw)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def ensure_universal_options(options: list[dict[str, str]]) -> list[dict[str, str]]:
    """Ensure every alignment question allows 'Not sure' and 'Something else'."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for opt in options:
        key = str(opt.get("key") or "").strip()
        label = str(opt.get("label") or "").strip()
        if not key or not label or key in seen:
            continue
        seen.add(key)
        out.append({"key": key, "label": label})
    if UNIVERSAL_NOT_SURE_KEY not in seen:
        out.append({"key": UNIVERSAL_NOT_SURE_KEY, "label": "Not sure"})
    if UNIVERSAL_SOMETHING_ELSE_KEY not in seen:
        out.append({"key": UNIVERSAL_SOMETHING_ELSE_KEY, "label": "Something else"})
    return out


def compute_expiry_iso(hours: int = 72) -> str:
    bounded = max(1, min(hours, 24 * 30))
    return (datetime.now(UTC) + timedelta(hours=bounded)).isoformat()


def is_expired(expires_at_iso: str) -> bool:
    try:
        dt = datetime.fromisoformat(expires_at_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return datetime.now(UTC) >= dt
    except ValueError:
        return True


def compare_question_answers(
    *,
    freelancer_ans: dict[str, str] | None,
    client_ans: dict[str, str] | None,
    resolution: dict[str, Any] | None,
) -> tuple[ComparisonState, str]:
    """Deterministically compare two sealed answers without any LLM auto-matching."""
    if not freelancer_ans or not client_ans:
        return "pending", "Waiting for both sides to submit independent answers."

    # Check dual approval first: exact same wording approved by both sides.
    if resolution:
        f_text = str(resolution.get("freelancer_text") or "").strip()
        c_text = str(resolution.get("client_text") or "").strip()
        if f_text and c_text and f_text == c_text:
            return (
                "agreed_by_both",
                "Both parties explicitly approved the exact same resolution wording.",
            )

    f_key = str(freelancer_ans.get("choice_key") or "").strip()
    c_key = str(client_ans.get("choice_key") or "").strip()
    f_free = str(freelancer_ans.get("free_text") or "").strip()
    c_free = str(client_ans.get("free_text") or "").strip()

    uncertain = {UNIVERSAL_NOT_SURE_KEY, UNIVERSAL_SOMETHING_ELSE_KEY}
    if f_key in uncertain or c_key in uncertain or f_free or c_free:
        return (
            "needs_review",
            "Contains 'Not sure', 'Something else', or free-text — review manually "
            "(never auto-matched).",
        )

    if f_key and c_key and f_key == c_key:
        return "match", MATCH_DISCLAIMER

    return "conflict", "Different structured choices recorded — resolve with dual approval."


def serialize_session_view(
    session: dict[str, Any],
    *,
    viewer: Literal["freelancer", "client"],
) -> dict[str, Any]:
    """Serialize a session while strictly redacting the other side's sealed answers."""
    questions: list[dict[str, Any]] = list(session.get("questions") or [])
    f_answers: dict[str, dict[str, str]] = dict(session.get("freelancer_answers") or {})
    c_answers: dict[str, dict[str, str]] = dict(session.get("client_answers") or {})
    resolutions: dict[str, dict[str, Any]] = dict(session.get("resolutions") or {})

    f_submitted = bool(session.get("freelancer_submitted"))
    c_submitted = bool(session.get("client_submitted"))
    both_submitted = f_submitted and c_submitted
    expired = is_expired(str(session.get("expires_at") or ""))

    rows: list[dict[str, Any]] = []
    counts = {
        "pending": 0,
        "match": 0,
        "conflict": 0,
        "needs_review": 0,
        "agreed_by_both": 0,
    }

    for q in questions:
        qid = str(q["id"])
        fa = f_answers.get(qid)
        ca = c_answers.get(qid)
        res = resolutions.get(qid)

        if both_submitted:
            state, explanation = compare_question_answers(
                freelancer_ans=fa,
                client_ans=ca,
                resolution=res,
            )
            shown_f = fa
            shown_c = ca
            shown_res = res
        else:
            state = "pending"
            explanation = (
                "Answers are sealed until both freelancer and client submit independently."
            )
            # Strict server-side sealing: never leak the other side's answer!
            shown_f = fa if viewer == "freelancer" else None
            shown_c = ca if viewer == "client" else None
            shown_res = None

        counts[state] += 1
        rows.append(
            {
                "id": qid,
                "code": q.get("code", "Q-01"),
                "question": q["question"],
                "version": int(q.get("version", 1)),
                "options": q.get("options") or [],
                "state": state,
                "explanation": explanation,
                "freelancer_answer": shown_f,
                "client_answer": shown_c,
                "resolution": shown_res,
            }
        )

    payload: dict[str, Any] = {
        "session_id": session["session_id"],
        "project_title": session.get("project_title", ""),
        "client_name": session.get("client_name", "Client"),
        "status": "expired" if expired else ("revealed" if both_submitted else "sealed"),
        "expired": expired,
        "expires_at": session.get("expires_at"),
        "created_at": session.get("created_at"),
        "freelancer_submitted": f_submitted,
        "client_submitted": c_submitted,
        "both_submitted": both_submitted,
        "provenance_notice": PROVENANCE_NOTICE,
        "match_disclaimer": MATCH_DISCLAIMER,
        "counts": counts,
        "questions": rows,
    }
    if viewer == "freelancer":
        token = str(session.get("raw_token") or "")
        payload["share_path"] = f"/align/{token}" if token else None
        payload["share_link_active"] = bool(session.get("token_hash")) and not expired
    return payload

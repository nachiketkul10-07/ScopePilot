"""
Idempotent seed service for the Hearth & Crumb Bakery cake-order demo.
Matches the exact client message and workflow described in the PRD & App Flow.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import RequestRecord, User
from app.rules.span_validator import compute_text_hash
from app.security import hash_password
from app.services.analysis_service import log_audit, run_analysis_pipeline

CAKE_DEMO_TEXT = (
    "I need a website where customers can order cakes and pay online. "
    "Keep it simple, and I want it before the festival season."
)


def ensure_demo_user(db: Session) -> User:
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == settings.demo_user_email.lower()))
    if not user:
        user = User(
            email=settings.demo_user_email.lower(),
            name=settings.demo_user_name,
            password_hash=hash_password(settings.demo_user_password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def ensure_demo_project(db: Session, force_reset: bool = False) -> RequestRecord:
    user = ensure_demo_user(db)
    existing = db.scalar(
        select(RequestRecord).where(
            RequestRecord.owner_id == user.id,
            RequestRecord.is_demo == True,  # noqa: E712
        )
    )
    if existing and not force_reset:
        return existing

    if existing and force_reset:
        db.delete(existing)
        db.commit()

    req = RequestRecord(
        owner_id=user.id,
        title="Hearth & Crumb Bakery — Cake Ordering Website",
        client_name="Hearth & Crumb Bakery",
        original_text=CAKE_DEMO_TEXT,
        text_hash=compute_text_hash(CAKE_DEMO_TEXT),
        profile="ecommerce",
        status="saved",
        engine_label="deterministic-rules-v1",
        is_demo=True,
    )
    db.add(req)
    db.commit()
    db.refresh(req)

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=req.id,
        entity="request",
        entity_id=req.id,
        action="request_saved",
        summary="Seeded Hearth & Crumb Bakery demo request with immutable SHA-256 hash.",
        after={"text_hash": req.text_hash, "profile": req.profile},
    )
    db.commit()

    run_analysis_pipeline(db, req, user.id)
    db.refresh(req)
    return req

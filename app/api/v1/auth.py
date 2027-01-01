"""Bearer session endpoints used by the ScopePilot frontend."""

from secrets import token_urlsafe
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import require_session
from app.config import Settings, get_settings
from app.db.session import get_db
from app.db.base import utcnow
from app.models.entities import AuditEvent, User, UserSession
from app.security import hash_password
from app.services import auth, email_codes

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginPayload(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailPayload(BaseModel):
    email: EmailStr
    purpose: Literal["register", "reset"]


class ResetPayload(LoginPayload):
    code: str = Field(pattern=r"^[0-9]{6}$")
    password: str = Field(min_length=12, max_length=128)


@router.get("/email-settings")
def email_settings(settings: Settings = Depends(get_settings)) -> dict:
    return {"enabled": settings.email_mode != "off",
            "preview": settings.email_mode == "local" and not settings.is_production}


@router.post("/email-code", status_code=204)
def email_code(payload: EmailPayload, request: Request, db: Session = Depends(get_db),
               settings: Settings = Depends(get_settings)) -> Response:
    email_codes.send(db, settings, payload.email.lower(), payload.purpose,
                     request.client.host if request.client else "unknown")
    return Response(status_code=204)


@router.post("/reset-password", status_code=204)
def reset_password(payload: ResetPayload, db: Session = Depends(get_db),
                   settings: Settings = Depends(get_settings)) -> Response:
    email = payload.email.lower()
    email_codes.consume(db, settings, email, "reset", payload.code)
    user = db.scalars(select(User).where(User.email == email)).one()
    user.password_hash = hash_password(payload.password)
    db.execute(update(UserSession).where(UserSession.user_id == user.id,
               UserSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
    db.commit()
    return Response(status_code=204)


class RegisterPayload(LoginPayload):
    code: str = Field(default="", max_length=6)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def _token_response(token: str, ctx: auth.AuthenticatedContext, name: str) -> dict:
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": str(ctx.user.id), "email": ctx.user.email, "name": name},
    }


@router.post("/register", status_code=201)
def register(
    payload: RegisterPayload,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if settings.email_mode != "off":
        email_codes.consume(db, settings, payload.email, "register", payload.code)
    token, ctx = auth.register_user(
        db, email=payload.email, password=payload.password, settings=settings,
        display_name=payload.name,
    )
    return _token_response(token, ctx, payload.name)


@router.post("/login")
def login(
    payload: LoginPayload,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    token, ctx = auth.login_user(
        db, email=payload.email.strip().lower(), password=payload.password,
        client_ip=request.client.host if request.client else "unknown", settings=settings,
    )
    event = db.scalar(
        select(AuditEvent).where(
            AuditEvent.owner_id == ctx.user.id,
            AuditEvent.entity_type == "user",
            AuditEvent.action == "registered",
        ).order_by(AuditEvent.created_at.desc()).limit(1)
    )
    name = (event.metadata_json.get("display_name") if event else None) or ctx.user.email.split("@")[0]
    return _token_response(token, ctx, name)


@router.post("/demo")
def demo(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    name = "Demo Reviewer"
    token, ctx = auth.register_user(
        db, email=f"demo-{token_urlsafe(18)}@scopepilot.invalid",
        password=token_urlsafe(32), settings=settings, display_name=name,
    )
    return _token_response(token, ctx, name)


@router.post("/logout", status_code=204)
def logout(
    ctx: auth.AuthenticatedContext = Depends(require_session),
    db: Session = Depends(get_db),
) -> Response:
    auth.logout_session(db, ctx=ctx)
    return Response(status_code=204)

"""Single-use inbox verification for signup and password recovery."""
import json
import secrets
from datetime import timedelta
from pathlib import Path
from urllib.request import Request, urlopen

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app.db.base import utcnow
from app.errors import AppError, RateLimitError
from app.models.entities import EmailChallenge as Challenge, User
from app.security import hmac_key_hash

TTL = timedelta(minutes=10)


def _key(settings, email, purpose):
    return hmac_key_hash(settings.secret_key, f"mail-{purpose}", email.lower())


def _deliver(settings, email, purpose, code):
    action = "create your account" if purpose == "register" else "reset your password"
    message = (f"Your ScopePilot code to {action} is {code}.\n"
               "It expires in 10 minutes. Never share this code. "
               "If you did not request it, ignore this message.")
    try:
        if settings.email_mode == "local" and not settings.is_production and settings.email_preview_dir:
            directory = Path(settings.email_preview_dir)
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (directory / f"{purpose}-{secrets.token_hex(8)}.txt").open("x", encoding="utf-8") as f:
                f.write(f"To: {email}\n\n{message}")
            return
        if settings.email_mode == "resend" and settings.resend_api_key and settings.mail_from:
            data = json.dumps({"from": settings.mail_from, "to": [email],
                               "subject": "Your ScopePilot verification code", "text": message})
            request = Request("https://api.resend.com/emails", data=data.encode(), headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json", "User-Agent": "ScopePilot/1.0",
            })
            with urlopen(request, timeout=8):
                return
    except OSError:
        pass
    raise AppError("Email delivery is unavailable. Please try again later.",
                   status_code=503, code="mail_unavailable")


def send(db, settings, email, purpose, ip):
    if settings.email_mode == "off" or (settings.email_mode == "local" and settings.is_production):
        raise AppError("Email delivery is disabled.", code="mail_disabled", status_code=503)
    now = utcnow()
    key = _key(settings, email, purpose)
    ip_hash = hmac_key_hash(settings.secret_key, "mail-ip", ip)
    db.execute(delete(Challenge).where(Challenge.sent_at < now - timedelta(hours=1)))
    count = db.scalar(select(func.count()).select_from(Challenge).where(
        Challenge.ip_hash == ip_hash, Challenge.sent_at > now - TTL))
    previous = db.get(Challenge, key, with_for_update=True)
    if count >= 10 or (previous and previous.sent_at > now - timedelta(seconds=60)):
        raise RateLimitError("Please wait before requesting another code.")
    code = f"{secrets.randbelow(1000000):06d}"
    can_send = purpose == "register" or db.scalar(select(User.id).where(User.email == email)) is not None
    row = previous or Challenge(key=key)
    row.ip_hash = ip_hash
    row.sent_at = now
    row.attempts = 0
    row.used = False
    row.digest = hmac_key_hash(settings.secret_key, key, code) if can_send else ""
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise RateLimitError("Please wait before requesting another code.") from None
    if can_send:
        _deliver(settings, email, purpose, code)


def consume(db, settings, email, purpose, code):
    if settings.email_mode == "off" or (settings.email_mode == "local" and settings.is_production):
        raise AppError("Email verification is unavailable.", status_code=503)
    key = _key(settings, email, purpose)
    digest = hmac_key_hash(settings.secret_key, key, code)
    claim = update(Challenge).where(
        Challenge.key == key, Challenge.sent_at > utcnow() - TTL,
        Challenge.used.is_(False), Challenge.attempts < 5,
    ).execution_options(synchronize_session=False)
    if db.execute(claim.where(Challenge.digest == digest).values(used=True)).rowcount != 1:
        db.execute(claim.where(Challenge.digest != digest).values(attempts=Challenge.attempts + 1))
        db.commit()
        raise AppError("Invalid or expired code. Check your latest email or request a new code.",
                       code="invalid_code")
    # The caller commits this claim together with the account or password change.

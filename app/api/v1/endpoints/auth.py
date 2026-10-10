import hashlib
import hmac
import logging
import os
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.email import EmailDeliveryError, EmailSender, get_email_sender
from app.core.security import create_access_token
from app.db.models import EmailLoginChallenge, Profile
from app.db.session import get_db

router = APIRouter()
logger = logging.getLogger("uvicorn.error")
NAME_PATTERN = re.compile(r"^([a-zA-Z]+)\.([a-zA-Z]+)_\d+$")


class EmailRequest(BaseModel):
    email: EmailStr


class EmailVerify(EmailRequest):
    code: str = Field(pattern=r"^\d{6}$")


class CodeSentResponse(BaseModel):
    message: str = "A login code has been sent."
    expires_in: int
    resend_after: int


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    is_new_user: bool


def _setting(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _code_hash(email: str, code: str) -> str:
    secret = os.getenv("OTP_SECRET")
    if not secret:
        raise RuntimeError("OTP_SECRET must be configured")
    return hmac.new(secret.encode(), f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def _name_from_email(email: str) -> str:
    local_part = email.split("@", 1)[0]
    match = NAME_PATTERN.fullmatch(local_part)
    return f"{match.group(1).capitalize()} {match.group(2).capitalize()}" if match else local_part


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@router.post("/email/request", response_model=CodeSentResponse, status_code=status.HTTP_202_ACCEPTED)
async def request_email_code(
    data: EmailRequest,
    db: AsyncSession = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
):
    email = data.email.lower()
    now = datetime.now(UTC)
    resend_seconds = _setting("OTP_RESEND_SECONDS", 60)
    max_hourly = _setting("OTP_MAX_SENDS_PER_HOUR", 5)
    latest = (
        (
            await db.execute(
                select(EmailLoginChallenge)
                .where(EmailLoginChallenge.email == email)
                .order_by(EmailLoginChallenge.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if latest and (now - _as_utc(latest.created_at)).total_seconds() < resend_seconds:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Please wait before requesting another code."
        )
    hourly_count = await db.scalar(
        select(func.count())
        .select_from(EmailLoginChallenge)
        .where(
            EmailLoginChallenge.email == email,
            EmailLoginChallenge.created_at >= now - timedelta(hours=1),
        )
    )
    if (hourly_count or 0) >= max_hourly:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many codes requested. Try again later."
        )

    code = f"{secrets.randbelow(1_000_000):06d}"
    expires_minutes = _setting("OTP_EXPIRE_MINUTES", 10)
    await db.execute(
        update(EmailLoginChallenge)
        .where(EmailLoginChallenge.email == email, EmailLoginChallenge.consumed_at.is_(None))
        .values(consumed_at=now)
    )
    db.add(
        EmailLoginChallenge(
            email=email,
            code_hash=_code_hash(email, code),
            expires_at=now + timedelta(minutes=expires_minutes),
            attempts_remaining=_setting("OTP_MAX_ATTEMPTS", 5),
        )
    )
    try:
        await sender.send_login_code(email, code, expires_minutes)
    except EmailDeliveryError as exc:
        logger.error("Login email delivery failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Unable to send login code."
        ) from exc
    await db.commit()
    return CodeSentResponse(expires_in=expires_minutes * 60, resend_after=resend_seconds)


@router.post("/email/verify", response_model=TokenResponse)
async def verify_email_code(data: EmailVerify, db: AsyncSession = Depends(get_db)):
    email = data.email.lower()
    challenge = (
        (
            await db.execute(
                select(EmailLoginChallenge)
                .where(EmailLoginChallenge.email == email, EmailLoginChallenge.consumed_at.is_(None))
                .order_by(EmailLoginChallenge.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    now = datetime.now(UTC)
    if not challenge or _as_utc(challenge.expires_at) <= now or challenge.attempts_remaining <= 0:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired login code.")
    if not hmac.compare_digest(challenge.code_hash, _code_hash(email, data.code)):
        challenge.attempts_remaining -= 1
        await db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired login code.")

    challenge.consumed_at = now
    profile = (await db.execute(select(Profile).where(Profile.email == email))).scalars().first()
    is_new_user = profile is None
    if profile is None:
        user_id = str(uuid.uuid4())
        profile = Profile(auth_id=user_id, email=email, full_name=_name_from_email(email), password_hash=None)
        db.add(profile)
    await db.commit()
    return TokenResponse(access_token=create_access_token(profile.auth_id, profile.email), is_new_user=is_new_user)

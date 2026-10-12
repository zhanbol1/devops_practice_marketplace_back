import os
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.db.models import Profile
from app.db.session import get_db

security = HTTPBearer(auto_error=False)
ALGORITHM = "HS256"
ADMIN_EMAIL = "uca_marketplace_admin@admin.com"


def is_admin_email(email: str) -> bool:
    return email.strip().lower() == ADMIN_EMAIL


def _secret() -> str:
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET must be configured")
    return secret


def create_access_token(user_id: str, email: str) -> str:
    expires = datetime.now(UTC) + timedelta(minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "1440")))
    return jwt.encode({"sub": user_id, "email": email, "exp": expires}, _secret(), algorithm=ALGORITHM)


def verify_token(token: str) -> dict:
    env = os.getenv("ENVIRONMENT", "local").lower()
    if env in ("local", "development", "test") and token.startswith("mock-"):
        name = token.removeprefix("mock-").removesuffix("-token") or "user"
        uid = f"mock-{name}-uid"
        return {"sub": uid, "uid": uid, "email": f"{name}@ucentralasia.org"}
    payload = jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    payload["uid"] = payload.get("sub")
    return payload


async def get_current_user(
    cred_auth: HTTPAuthorizationCredentials = Depends(security), db: AsyncSession = Depends(get_db)
) -> Profile:
    if not cred_auth or not cred_auth.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = verify_token(cred_auth.credentials)
        user_id = payload.get("sub") or payload.get("uid")
        if not user_id:
            raise JWTError("Token subject is missing")
    except (JWTError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    result = await db.execute(select(Profile).where(Profile.auth_id == user_id).options(selectinload(Profile.items)))
    profile = result.scalars().first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account no longer exists.")
    return profile

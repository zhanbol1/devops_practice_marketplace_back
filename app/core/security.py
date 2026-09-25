import os

import firebase_admin
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, credentials
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.db.models import Profile
from app.db.session import get_db

security = HTTPBearer(auto_error=False)

PROJECT_ID = os.getenv("GCP_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT") or "marketplace-auth-a9e6b"

storage_emu = os.getenv("STORAGE_EMULATOR_HOST") or os.getenv("FIREBASE_STORAGE_EMULATOR_HOST")
if storage_emu:
    if not storage_emu.startswith("http"):
        storage_emu = f"http://{storage_emu}"
    os.environ["STORAGE_EMULATOR_HOST"] = storage_emu
    os.environ["FIREBASE_STORAGE_EMULATOR_HOST"] = storage_emu

# Lazy initialization of Firebase Admin SDK
if not firebase_admin._apps:
    _env = os.getenv("ENVIRONMENT", "local").lower()
    if _env in ("local", "development", "test"):
        # Skip ApplicationDefault() outright: off-GCP it falls through to a
        # GCE metadata-server lookup (169.254.169.254) that isn't reachable
        # and can hang for several minutes before timing out (seen as an
        # 11+ minute stall in GitHub Actions).
        firebase_admin.initialize_app(options={"projectId": PROJECT_ID})
    else:
        try:
            # Tries to load default credentials (e.g. on GCP Environment)
            cred = credentials.ApplicationDefault()
            firebase_admin.initialize_app(cred, options={"projectId": PROJECT_ID})
        except Exception:
            firebase_admin.initialize_app(options={"projectId": PROJECT_ID})


def verify_token(token: str) -> dict:
    """
    Verifies a token with Firebase Auth, or returns mock data in local environments.
    """
    env = os.getenv("ENVIRONMENT", "local").lower()

    # Check for mock token in local/development/test environment
    # Exclude generic 'mock-token' which is used by tests to patch verify_id_token
    if env in ("local", "development", "test") and token.startswith("mock-") and token != "mock-token":
        uid = token
        if "buyer" in token:
            email = "buyer@ucentralasia.org"
            uid = "mock-buyer-uid"
        elif "seller" in token:
            email = "seller@ucentralasia.org"
            uid = "mock-seller-uid"
        elif "admin" in token:
            email = "admin@ucentralasia.org"
            uid = "mock-admin-uid"
        else:
            username = token.replace("mock-", "")
            email = f"{username}@ucentralasia.org"
            uid = f"mock-{username}-uid"

        return {
            "uid": uid,
            "email": email,
            "name": email.split("@")[0]
            .replace(".", " ")
            .title(),  # TODO: email example: name.surname_2029@ucentralasia.org
        }

    return auth.verify_id_token(token)


async def get_current_user(
    cred_auth: HTTPAuthorizationCredentials = Depends(security), db: AsyncSession = Depends(get_db)
) -> Profile:
    allow_bypass = os.getenv("ALLOW_AUTH_BYPASS", "false").lower() in ("1", "true", "yes")

    if not cred_auth or not cred_auth.credentials:
        if allow_bypass:
            admin_email = "admin@ucentralasia.org"
            admin_uid = "mock-admin-uid"
            result = await db.execute(
                select(Profile).where(Profile.firebase_uid == admin_uid).options(selectinload(Profile.items))
            )
            profile = result.scalars().first()
            if not profile:
                profile = Profile(firebase_uid=admin_uid, email=admin_email, full_name="Admin Swagger Bypass")
                db.add(profile)
                await db.commit()
                await db.refresh(profile)
            return profile

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = cred_auth.credentials
    try:
        decoded_token = verify_token(token)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired Firebase Auth ID Token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    firebase_uid = decoded_token.get("uid")
    email = decoded_token.get("email")

    if not firebase_uid or not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is missing uid or email.",
        )

    # Fetch profile with its items loaded eagerly to avoid LazyLoading errors in async operations
    result = await db.execute(
        select(Profile).where(Profile.firebase_uid == firebase_uid).options(selectinload(Profile.items))
    )
    profile = result.scalars().first()

    if not profile:
        # Auto-create profile if authenticated in Firebase but doesn't exist in PostgreSQL
        full_name = email.split("@")[0].replace(".", " ").title()
        profile = Profile(firebase_uid=firebase_uid, email=email, full_name=full_name)
        db.add(profile)
        try:
            await db.commit()
        except IntegrityError:
            # Lost a race with a concurrent request that created the same profile first.
            await db.rollback()

        # Re-fetch (covers both the freshly created profile and the concurrent-create case)
        result = await db.execute(
            select(Profile).where(Profile.firebase_uid == firebase_uid).options(selectinload(Profile.items))
        )
        profile = result.scalars().first()

    return profile

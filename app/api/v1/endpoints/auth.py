import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.security import create_access_token
from app.db.models import Profile
from app.db.session import get_db

router = APIRouter()
hasher = PasswordHasher()


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Registration(Credentials):
    full_name: str = Field(min_length=2, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(data: Registration, db: AsyncSession = Depends(get_db)):
    email = data.email.lower()
    if (await db.execute(select(Profile).where(Profile.email == email))).scalars().first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    user_id = str(uuid.uuid4())
    profile = Profile(
        auth_id=user_id,
        email=email,
        full_name=data.full_name,
        password_hash=hasher.hash(data.password),
    )
    db.add(profile)
    await db.commit()
    return TokenResponse(access_token=create_access_token(user_id, email))


@router.post("/login", response_model=TokenResponse)
async def login(data: Credentials, db: AsyncSession = Depends(get_db)):
    profile = (await db.execute(select(Profile).where(Profile.email == data.email.lower()))).scalars().first()
    try:
        if not profile or not profile.password_hash:
            raise VerifyMismatchError
        hasher.verify(profile.password_hash, data.password)
    except VerifyMismatchError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.") from exc
    return TokenResponse(access_token=create_access_token(profile.auth_id, profile.email))

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.security import get_current_user
from app.db.models import ItemStatus, Profile
from app.db.session import get_db
from app.schemas.item import ItemResponse
from app.schemas.profile import FCMTokenUpdate, ProfilePublicResponse, ProfileResponse, ProfileUpdate

router = APIRouter()


@router.get("/me", response_model=ProfileResponse)
async def get_my_profile(current_user: Profile = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=ProfileResponse)
async def update_my_profile(
    profile_update: ProfileUpdate,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if profile_update.full_name is not None:
        current_user.full_name = profile_update.full_name
    if profile_update.avatar_url is not None:
        current_user.avatar_url = profile_update.avatar_url

    db.add(current_user)
    await db.commit()

    # Re-fetch profile with items eager loaded to prevent lazy loading errors
    result = await db.execute(select(Profile).where(Profile.id == current_user.id).options(selectinload(Profile.items)))
    return result.scalars().first()


@router.post("/me/fcm-token", response_model=ProfileResponse)
async def update_fcm_token(
    fcm_in: FCMTokenUpdate,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_user.fcm_token = fcm_in.fcm_token
    db.add(current_user)
    await db.commit()

    result = await db.execute(select(Profile).where(Profile.id == current_user.id).options(selectinload(Profile.items)))
    return result.scalars().first()


@router.get("/me/favorites", response_model=list[ItemResponse])
async def get_my_favorites(
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Profile).where(Profile.id == current_user.id).options(selectinload(Profile.favorites))
    )
    user_profile = res.scalars().first()
    if not user_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found",
        )

    favorites_slice = user_profile.favorites[offset : offset + limit]
    return favorites_slice


@router.get("/{user_id}", response_model=ProfilePublicResponse)
async def get_public_profile(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    # Fetch public profile and its items
    result = await db.execute(select(Profile).where(Profile.id == user_id).options(selectinload(Profile.items)))
    profile = result.scalars().first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found",
        )

    # Filter items relationship to only show active ones for the public view
    active_items = [item for item in profile.items if item.status == ItemStatus.active]

    return ProfilePublicResponse(
        id=profile.id,
        full_name=profile.full_name,
        email=profile.email,
        avatar_url=profile.avatar_url,
        created_at=profile.created_at,
        items=active_items,
    )

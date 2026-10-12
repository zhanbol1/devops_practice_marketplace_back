import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.security import get_current_user, is_admin_email
from app.db.models import Item, ItemStatus, Profile
from app.db.session import get_db
from app.schemas.item import ItemCreate, ItemResponse, ItemUpdate

router = APIRouter()


@router.get("", response_model=list[ItemResponse])
async def list_items(
    q: str | None = None,
    search: str | None = None,
    category: str | None = None,
    price_min: float | None = None,
    min_price: float | None = None,
    price_max: float | None = None,
    max_price: float | None = None,
    sort_by: str = "date_desc",
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = select(Item).where(Item.status == ItemStatus.active)

    search_val = q if q is not None else search
    if search_val:
        search_filter = f"%{search_val}%"
        query = query.where((Item.title.ilike(search_filter)) | (Item.description.ilike(search_filter)))

    if category:
        query = query.where(Item.category.ilike(category))

    p_min = price_min if price_min is not None else min_price
    if p_min is not None:
        query = query.where(Item.price >= p_min)

    p_max = price_max if price_max is not None else max_price
    if p_max is not None:
        query = query.where(Item.price <= p_max)

    if sort_by == "price_asc":
        query = query.order_by(Item.price.asc())
    elif sort_by == "price_desc":
        query = query.order_by(Item.price.desc())
    else:
        query = query.order_by(Item.created_at.desc())

    query = query.limit(limit).offset(offset)
    result = await db.execute(query)
    return result.scalars().all()


@router.post("", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
async def create_item(
    item_in: ItemCreate,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    db_item = Item(
        seller_id=current_user.id,
        title=item_in.title,
        description=item_in.description,
        price=item_in.price,
        images=item_in.images,
        image_positions=[position.model_dump() for position in item_in.image_positions],
        category=item_in.category,
        status=ItemStatus.active,
    )
    db.add(db_item)
    await db.commit()
    await db.refresh(db_item)
    return db_item


@router.get("/{item_id}", response_model=ItemResponse)
async def get_item(
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Item).where(Item.id == item_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )
    return item


@router.put("/{item_id}", response_model=ItemResponse)
async def update_item(
    item_id: uuid.UUID,
    item_update: ItemUpdate,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Item).where(Item.id == item_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    if item.seller_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this item",
        )

    update_data = item_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(item, field, value)

    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


@router.delete("/{item_id}", response_model=ItemResponse)
async def delete_item(
    item_id: uuid.UUID,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Item).where(Item.id == item_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    if item.seller_id != current_user.id and not is_admin_email(current_user.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to archive this item",
        )

    # Soft delete: change status to archived
    item.status = ItemStatus.archived
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


@router.post("/{item_id}/favorite", status_code=status.HTTP_200_OK)
async def favorite_item(
    item_id: uuid.UUID,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Item).where(Item.id == item_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    if item.seller_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot favorite your own item",
        )

    # Load favorites eagerly to modify
    res = await db.execute(
        select(Profile).where(Profile.id == current_user.id).options(selectinload(Profile.favorites))
    )
    user_profile = res.scalars().first()

    if user_profile and item not in user_profile.favorites:
        user_profile.favorites.append(item)
        db.add(user_profile)
        await db.commit()

    return {"message": "Item added to favorites"}


@router.delete("/{item_id}/favorite", status_code=status.HTTP_200_OK)
async def unfavorite_item(
    item_id: uuid.UUID,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Load user favorites
    res = await db.execute(
        select(Profile).where(Profile.id == current_user.id).options(selectinload(Profile.favorites))
    )
    user_profile = res.scalars().first()

    if user_profile:
        item_in_favorites = next((x for x in user_profile.favorites if x.id == item_id), None)
        if item_in_favorites:
            user_profile.favorites.remove(item_in_favorites)
            db.add(user_profile)
            await db.commit()

    return {"message": "Item removed from favorites"}

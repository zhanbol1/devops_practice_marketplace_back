"""Permanently remove archived listings and their managed image objects."""

import asyncio

from sqlalchemy import select

from app.core.storage import delete_images_from_storage
from app.db.models import Item, ItemStatus
from app.db.session import AsyncSessionLocal, async_engine


async def purge_archived_items() -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Item).where(Item.status == ItemStatus.archived))
        items = list(result.scalars().all())
        for item in items:
            await delete_images_from_storage(item.images)
            await session.delete(item)
        await session.commit()
        return len(items)


async def main() -> None:
    try:
        deleted_count = await purge_archived_items()
        print(f"Permanently deleted {deleted_count} archived listing(s).")
    finally:
        await async_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

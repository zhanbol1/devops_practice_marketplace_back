"""Delete listings while preserving conversations and image placeholders."""

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import delete_images_from_storage
from app.db.models import Item, Message


async def delete_listing(db: AsyncSession, item: Item) -> None:
    await delete_images_from_storage(item.images)
    if item.images:
        # Threads can be reused for another listing, so match the actual photos
        # throughout message history rather than only the room's current item.
        await db.execute(
            update(Message).where(Message.image_url.in_(item.images)).values(image_url=None, image_deleted=True)
        )
    await db.delete(item)

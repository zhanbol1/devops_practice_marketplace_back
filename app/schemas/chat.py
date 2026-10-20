import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.item import ItemResponse


class ChatRoomCreate(BaseModel):
    item_id: uuid.UUID
    initial_message: str | None = Field(None, min_length=1, max_length=5000)


class MessageBase(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    image_url: str | None = None


class MessageCreate(MessageBase):
    pass


class MessageResponse(MessageBase):
    model_config = ConfigDict(from_attributes=True)

    image_deleted: bool = False
    id: uuid.UUID
    room_id: uuid.UUID
    sender_id: uuid.UUID
    created_at: datetime


class ChatRoomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID | None
    buyer_id: uuid.UUID
    seller_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    item: ItemResponse | None
    last_message: MessageResponse | None = None
    unread_count: int = 0


MessageResponse.model_rebuild()
ChatRoomResponse.model_rebuild()

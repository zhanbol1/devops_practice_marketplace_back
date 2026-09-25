import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.item import ItemResponse


class ProfileBase(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=255)
    avatar_url: str | None = Field(None, max_length=1024)


class FCMTokenUpdate(BaseModel):
    fcm_token: str = Field(..., min_length=1, max_length=255)


# Private view of profile (current user viewing themselves)
class ProfileResponse(ProfileBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    firebase_uid: str
    email: str
    avatar_url: str | None = None
    fcm_token: str | None = None
    created_at: datetime
    updated_at: datetime
    items: list[ItemResponse] = []


# Public view of profile (other users viewing this profile)
class ProfilePublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    avatar_url: str | None = None
    created_at: datetime
    items: list[ItemResponse] = []  # Typically only active items


ProfileResponse.model_rebuild()
ProfilePublicResponse.model_rebuild()

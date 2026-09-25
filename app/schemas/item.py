import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.db.models import ItemStatus


class ItemBase(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str | None = Field(None, max_length=2000)
    price: Decimal = Field(..., gt=Decimal("0.0"), decimal_places=2)
    images: list[str] = Field(default_factory=list)
    category: str | None = Field(None, max_length=100)

    @field_validator("price")
    @classmethod
    def validate_price(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("Price must be greater than zero")
        return v

    @field_serializer("price")
    def serialize_price(self, v: Decimal) -> float:
        return float(v)


class ItemCreate(ItemBase):
    pass


class ItemUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=255)
    description: str | None = Field(None, max_length=2000)
    price: Decimal | None = Field(None, gt=Decimal("0.0"), decimal_places=2)
    images: list[str] | None = None
    status: ItemStatus | None = None
    category: str | None = Field(None, max_length=100)

    @field_validator("price")
    @classmethod
    def validate_price(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and v <= 0:
            raise ValueError("Price must be greater than zero")
        return v


class ItemResponse(ItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    seller_id: uuid.UUID
    status: ItemStatus
    created_at: datetime
    updated_at: datetime


ItemBase.model_rebuild()
ItemCreate.model_rebuild()
ItemUpdate.model_rebuild()
ItemResponse.model_rebuild()

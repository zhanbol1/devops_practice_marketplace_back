from fastapi import APIRouter, Depends, File, UploadFile, status
from pydantic import BaseModel

from app.core.security import get_current_user
from app.core.storage import upload_image_to_storage
from app.db.models import Profile

router = APIRouter()


class ImageUploadResponse(BaseModel):
    url: str


@router.post("/images", response_model=ImageUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_image(
    file: UploadFile = File(...),
    current_user: Profile = Depends(get_current_user),
):
    url = await upload_image_to_storage(file)
    return ImageUploadResponse(url=url)

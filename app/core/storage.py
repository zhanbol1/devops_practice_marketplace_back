import logging
import os
import uuid

import firebase_admin
from fastapi import HTTPException, UploadFile, status
from firebase_admin import storage
from google.auth.credentials import AnonymousCredentials
from google.cloud import storage as gcs_storage

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
logger = logging.getLogger("uvicorn.error")

# Magic byte signatures for supported image formats
_IMAGE_SIGNATURES: list[tuple[bytes, str, str]] = [
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"GIF87a", "image/gif", "gif"),
    (b"GIF89a", "image/gif", "gif"),
    (b"RIFF", "image/webp", "webp"),  # RIFF....WEBP — checked below
]


def _detect_image_type(data: bytes) -> tuple[str, str] | None:
    """
    Inspect the first bytes of *data* and return (content_type, extension)
    if the bytes match a supported image format, otherwise return None.
    """
    for sig, ct, ext in _IMAGE_SIGNATURES:
        if data[: len(sig)] == sig:
            # Extra check for WEBP: bytes 8-12 must be b"WEBP"
            if ct == "image/webp" and data[8:12] != b"WEBP":
                continue
            return ct, ext
    return None


async def upload_image_to_storage(file: UploadFile) -> str:
    """
    Validates file bytes (magic numbers) and size, then uploads the file to
    Firebase Storage bucket.  Returns the public URL of the uploaded image.
    """
    # Read file content first so we can validate bytes
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File size exceeds maximum limit of 5MB.")

    detected = _detect_image_type(contents)
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file content. Only JPG, PNG, WEBP, and GIF images are allowed.",
        )
    _, ext = detected

    unique_filename = f"items/{uuid.uuid4()}.{ext}"

    bucket_name = os.getenv("FIREBASE_STORAGE_BUCKET") or os.getenv("GCP_STORAGE_BUCKET") or "default-bucket"
    raw_emulator = os.getenv("STORAGE_EMULATOR_HOST") or os.getenv("FIREBASE_STORAGE_EMULATOR_HOST")

    if raw_emulator:
        emulator_url = raw_emulator if raw_emulator.startswith("http") else f"http://{raw_emulator}"
        os.environ["STORAGE_EMULATOR_HOST"] = emulator_url
        os.environ["FIREBASE_STORAGE_EMULATOR_HOST"] = emulator_url
    else:
        emulator_url = None

    # 1. Storage Emulator Mode
    if emulator_url:
        try:
            project_id = os.getenv("GCP_PROJECT", "marketplace-auth-a9e6b")
            client = gcs_storage.Client(project=project_id, credentials=AnonymousCredentials())
            bucket = client.bucket(bucket_name)
            blob = bucket.blob(unique_filename)
            blob.upload_from_string(contents, content_type=file.content_type)
            encoded_filename = unique_filename.replace("/", "%2F")
            return f"{emulator_url}/v0/b/{bucket_name}/o/{encoded_filename}?alt=media"
        except Exception as e:
            logger.error(f"Storage Emulator upload failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Storage emulator upload failed. Check that the Firebase Storage emulator is running.",
            )

    # 2. Real Production Firebase Storage Upload
    if not firebase_admin._apps:
        logger.error("Firebase Admin SDK is not initialized. Cannot upload to storage.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Storage service is not available.",
        )

    try:
        bucket = storage.bucket(bucket_name)
        blob = bucket.blob(unique_filename)
        blob.upload_from_string(contents, content_type=file.content_type)
        try:
            blob.make_public()
            return blob.public_url
        except Exception as e:
            logger.warning(f"Could not make blob public, falling back to constructed URL: {e}")
            return f"https://storage.googleapis.com/{bucket_name}/{unique_filename}"
    except Exception as e:
        logger.error(f"Production Firebase Storage upload failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Image upload failed. Please try again later.",
        )

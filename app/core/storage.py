import asyncio
import io
import json
import logging
import os
import uuid

from fastapi import HTTPException, UploadFile, status
from minio import Minio
from minio.error import S3Error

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


def _upload(contents: bytes, object_name: str, content_type: str) -> str:
    endpoint = os.getenv("S3_ENDPOINT", "storage:8333")
    access_key = os.getenv("S3_ACCESS_KEY", "localaccess")
    secret_key = os.getenv("S3_SECRET_KEY", "localsecret")
    bucket = os.getenv("S3_BUCKET", "marketplace")
    secure = os.getenv("S3_SECURE", "false").lower() in ("1", "true", "yes")
    client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=secure)
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    client.set_bucket_policy(
        bucket,
        json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": ["*"]},
                        "Action": ["s3:GetObject"],
                        "Resource": [f"arn:aws:s3:::{bucket}/*"],
                    }
                ],
            }
        ),
    )
    client.put_object(bucket, object_name, io.BytesIO(contents), len(contents), content_type=content_type)
    public_url = os.getenv("S3_PUBLIC_URL", "http://localhost/storage").rstrip("/")
    return f"{public_url}/{bucket}/{object_name}"


def _delete_objects(object_names: list[str]) -> None:
    endpoint = os.getenv("S3_ENDPOINT", "storage:8333")
    access_key = os.getenv("S3_ACCESS_KEY", "localaccess")
    secret_key = os.getenv("S3_SECRET_KEY", "localsecret")
    bucket = os.getenv("S3_BUCKET", "marketplace")
    secure = os.getenv("S3_SECURE", "false").lower() in ("1", "true", "yes")
    client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=secure)
    for object_name in object_names:
        client.remove_object(bucket, object_name)


async def delete_images_from_storage(urls: list[str]) -> None:
    """Delete only image URLs owned by this deployment's configured bucket."""
    bucket = os.getenv("S3_BUCKET", "marketplace")
    public_url = os.getenv("S3_PUBLIC_URL", "http://localhost/storage").rstrip("/")
    managed_prefix = f"{public_url}/{bucket}/"
    object_names = [url.removeprefix(managed_prefix) for url in urls if url.startswith(managed_prefix)]
    object_names = [name for name in object_names if name]
    if object_names:
        await asyncio.to_thread(_delete_objects, object_names)


async def upload_image_to_storage(file: UploadFile) -> str:
    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File size exceeds maximum limit of 5MB.")

    detected = _detect_image_type(contents)
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file content. Only JPG, PNG, WEBP, and GIF images are allowed.",
        )
    content_type, ext = detected
    object_name = f"items/{uuid.uuid4()}.{ext}"
    try:
        return await asyncio.to_thread(_upload, contents, object_name, content_type)
    except S3Error as exc:
        logger.exception(
            "Image upload failed in object storage (code=%s, message=%s, resource=%s)",
            exc.code,
            exc.message,
            exc.resource,
        )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Image upload failed.") from exc

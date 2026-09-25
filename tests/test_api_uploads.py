import io
import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from tests.db_helper import TestingSessionLocal, engine, override_get_db

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import Profile
from app.db.session import get_db
from app.main import app

mock_profile = None


async def override_get_current_user():
    return mock_profile


class TestApiUploads(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app.dependency_overrides[get_current_user] = override_get_current_user
        app.dependency_overrides[get_db] = override_get_db

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        global mock_profile
        async with TestingSessionLocal() as session:
            mock_profile = Profile(
                firebase_uid="mock-uploader-uid",
                email="uploader@ucentralasia.org",
                full_name="Uploader Student",
            )
            session.add(mock_profile)
            await session.commit()
            await session.refresh(mock_profile)

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    def test_upload_valid_image(self):
        with TestClient(app) as client:
            image_content = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00\x60\x00\x60\x00\x00"
            files = {"file": ("test_item.jpg", io.BytesIO(image_content), "image/jpeg")}
            # Mock storage upload so the test doesn't need real Firebase credentials
            mock_url = "https://storage.example.com/items/test.jpg"
            patch_target = "app.api.v1.endpoints.uploads.upload_image_to_storage"
            with patch(patch_target, new_callable=AsyncMock, return_value=mock_url):
                response = client.post(
                    "/api/v1/uploads/images", headers={"Authorization": "Bearer mock-token"}, files=files
                )
            self.assertEqual(response.status_code, 201)
            data = response.json()
            self.assertIn("url", data)
            self.assertTrue(data["url"].startswith("http"))

    def test_upload_invalid_file_type(self):
        with TestClient(app) as client:
            pdf_content = b"%PDF-1.4 header text"
            files = {"file": ("malicious.pdf", io.BytesIO(pdf_content), "application/pdf")}
            response = client.post(
                "/api/v1/uploads/images", headers={"Authorization": "Bearer mock-token"}, files=files
            )
            self.assertEqual(response.status_code, 400)
            data = response.json()
            # Error message now reflects magic-byte validation (not just Content-Type header)
            self.assertIn("Invalid file content", data["detail"])

    def test_upload_exceeds_size_limit(self):
        with TestClient(app) as client:
            large_content = b"0" * (5 * 1024 * 1024 + 1)  # 5MB + 1 byte
            files = {"file": ("large_image.png", io.BytesIO(large_content), "image/png")}
            response = client.post(
                "/api/v1/uploads/images", headers={"Authorization": "Bearer mock-token"}, files=files
            )
            self.assertEqual(response.status_code, 400)
            data = response.json()
            self.assertIn("exceeds maximum limit", data["detail"])

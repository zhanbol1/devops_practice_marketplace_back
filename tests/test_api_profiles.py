import os
import unittest

from fastapi.testclient import TestClient

from tests.db_helper import TestingSessionLocal, engine, override_get_db

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import Item, ItemStatus, Profile
from app.db.session import get_db
from app.main import app

# Global mock profile instance
mock_profile = Profile(
    firebase_uid="mock-firebase-uid-123",
    email="test.student@ucentralasia.org",
    full_name="Test Student",
    items=[],
)


async def override_get_current_user():
    return mock_profile


class TestApiProfiles(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app.dependency_overrides[get_current_user] = override_get_current_user
        app.dependency_overrides[get_db] = override_get_db

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        global mock_profile
        async with TestingSessionLocal() as session:
            mock_profile = Profile(
                firebase_uid="mock-firebase-uid-123",
                email="test.student@ucentralasia.org",
                full_name="Test Student",
                items=[],
            )
            session.add(mock_profile)
            await session.commit()

            # Reload mock_profile with items eagerly loaded to prevent lazy loading errors
            from sqlalchemy.future import select
            from sqlalchemy.orm import selectinload

            result = await session.execute(
                select(Profile).where(Profile.id == mock_profile.id).options(selectinload(Profile.items))
            )
            mock_profile = result.scalars().first()

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    def test_get_my_profile(self):
        with TestClient(app) as client:
            response = client.get("/api/v1/profiles/me", headers={"Authorization": "Bearer mock-token"})
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["email"], "test.student@ucentralasia.org")
            self.assertEqual(data["full_name"], "Test Student")
            self.assertEqual(data["firebase_uid"], "mock-firebase-uid-123")

    def test_update_my_profile(self):
        with TestClient(app) as client:
            response = client.put(
                "/api/v1/profiles/me",
                headers={"Authorization": "Bearer mock-token"},
                json={"full_name": "Updated Name"},
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["full_name"], "Updated Name")

    def test_update_fcm_token(self):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/profiles/me/fcm-token",
                headers={"Authorization": "Bearer mock-token"},
                json={"fcm_token": "sample-fcm-token-abc-123"},
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["fcm_token"], "sample-fcm-token-abc-123")

    async def test_get_public_profile(self):
        async with TestingSessionLocal() as session:
            public_user = Profile(
                firebase_uid="mock-firebase-uid-456",
                email="another.student@ucentralasia.org",
                full_name="Another Student",
            )
            session.add(public_user)
            await session.commit()
            await session.refresh(public_user)

            item1 = Item(
                seller_id=public_user.id,
                title="Active Laptop",
                description="A good laptop",
                price=500.0,
                status=ItemStatus.active,
                images=["http://example.com/laptop.jpg"],
            )
            item2 = Item(
                seller_id=public_user.id,
                title="Sold Phone",
                description="An old phone",
                price=200.0,
                status=ItemStatus.sold,
                images=[],
            )
            session.add_all([item1, item2])
            await session.commit()

            public_id = public_user.id

        with TestClient(app) as client:
            response = client.get(f"/api/v1/profiles/{public_id}")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["full_name"], "Another Student")
            self.assertEqual(data["email"], "another.student@ucentralasia.org")
            self.assertNotIn("firebase_uid", data)
            self.assertEqual(len(data["items"]), 1)
            self.assertEqual(data["items"][0]["title"], "Active Laptop")

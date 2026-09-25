import os
import unittest
import uuid

from fastapi import HTTPException, status
from fastapi.testclient import TestClient
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import Item, ItemStatus, Profile
from app.db.session import get_db
from app.main import app
from tests.db_helper import TestingSessionLocal, engine, override_get_db

mock_user = None


async def override_get_current_user():
    if mock_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return mock_user


class TestApiFavorites(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app.dependency_overrides[get_current_user] = override_get_current_user
        app.dependency_overrides[get_db] = override_get_db
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        global mock_user
        async with TestingSessionLocal() as session:
            mock_user = Profile(
                firebase_uid="mock-favorites-user",
                email="favorite.student@ucentralasia.org",
                full_name="Favorite Student",
            )
            session.add(mock_user)
            await session.commit()

            result = await session.execute(
                select(Profile).where(Profile.id == mock_user.id).options(selectinload(Profile.favorites))
            )
            mock_user = result.scalars().first()

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    async def test_favorite_flow(self):
        # Create another user's item
        async with TestingSessionLocal() as session:
            other_user = Profile(
                firebase_uid="mock-other-uid",
                email="other@ucentralasia.org",
                full_name="Other Student",
            )
            session.add(other_user)
            await session.commit()

            item = Item(
                seller_id=other_user.id,
                title="Chemistry Book",
                description="Organic Chemistry 2nd Edition",
                price=20.00,
                status=ItemStatus.active,
                images=[],
            )
            session.add(item)
            await session.commit()
            item_id = item.id

        with TestClient(app) as client:
            # 1. Favorite the item
            res = client.post(
                f"/api/v1/items/{item_id}/favorite",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["message"], "Item added to favorites")

            # 2. Get favorites list
            res = client.get(
                "/api/v1/profiles/me/favorites",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 200)
            favorites = res.json()
            self.assertEqual(len(favorites), 1)
            self.assertEqual(favorites[0]["title"], "Chemistry Book")

            # 3. Unfavorite the item
            res = client.delete(
                f"/api/v1/items/{item_id}/favorite",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["message"], "Item removed from favorites")

            # 4. Get favorites list after removal
            res = client.get(
                "/api/v1/profiles/me/favorites",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(len(res.json()), 0)

    async def test_favorite_own_item(self):
        # Create own item
        async with TestingSessionLocal() as session:
            own_item = Item(
                seller_id=mock_user.id,
                title="My Laptop",
                price=500.00,
                status=ItemStatus.active,
                images=[],
            )
            session.add(own_item)
            await session.commit()
            item_id = own_item.id

        with TestClient(app) as client:
            # Attempt to favorite own item
            res = client.post(
                f"/api/v1/items/{item_id}/favorite",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 400)
            self.assertEqual(res.json()["detail"], "Cannot favorite your own item")

    async def test_favorite_non_existent_item(self):
        with TestClient(app) as client:
            random_id = uuid.uuid4()

            res = client.post(
                f"/api/v1/items/{random_id}/favorite",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 404)
            self.assertEqual(res.json()["detail"], "Item not found")

    async def test_favorite_pagination(self):
        async with TestingSessionLocal() as session:
            other_user = Profile(
                firebase_uid="mock-seller-2",
                email="seller2@ucentralasia.org",
                full_name="Seller Two",
            )
            session.add(other_user)
            await session.commit()

            items = [Item(seller_id=other_user.id, title=f"Item {i}", price=10.00 * i, images=[]) for i in range(1, 4)]
            session.add_all(items)
            await session.commit()
            item_ids = [item.id for item in items]

        with TestClient(app) as client:
            # Favorite all 3 items
            for item_id in item_ids:
                res = client.post(
                    f"/api/v1/items/{item_id}/favorite",
                    headers={"Authorization": "Bearer mock-token"},
                )
                self.assertEqual(res.status_code, 200)

            # Test limit 2, offset 0
            res = client.get(
                "/api/v1/profiles/me/favorites?limit=2&offset=0",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(len(res.json()), 2)

            # Test limit 2, offset 2
            res = client.get(
                "/api/v1/profiles/me/favorites?limit=2&offset=2",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(len(res.json()), 1)

    async def test_favorite_unauthorized(self):
        global mock_user
        mock_user = None

        with TestClient(app) as client:
            random_id = uuid.uuid4()

            res = client.post(f"/api/v1/items/{random_id}/favorite")
            self.assertEqual(res.status_code, 401)

            res = client.get("/api/v1/profiles/me/favorites")
            self.assertEqual(res.status_code, 401)

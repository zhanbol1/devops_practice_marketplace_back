import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from tests.db_helper import TestingSessionLocal, engine, override_get_db

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import ChatRoom, Item, ItemStatus, Message, Profile
from app.db.session import get_db
from app.main import app

# Global active user profile
mock_user = Profile(
    auth_id="mock-items-owner",
    email="owner.student@ucentralasia.org",
    full_name="Owner Student",
    items=[],
)


async def override_get_current_user():
    return mock_user


class TestApiItems(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app.dependency_overrides[get_current_user] = override_get_current_user
        app.dependency_overrides[get_db] = override_get_db

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        global mock_user
        async with TestingSessionLocal() as session:
            mock_user = Profile(
                auth_id="mock-items-owner",
                email="owner.student@ucentralasia.org",
                full_name="Owner Student",
                items=[],
            )
            session.add(mock_user)
            await session.commit()

            # Reload mock_user with items eagerly loaded
            from sqlalchemy.future import select
            from sqlalchemy.orm import selectinload

            result = await session.execute(
                select(Profile).where(Profile.id == mock_user.id).options(selectinload(Profile.items))
            )
            mock_user = result.scalars().first()

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    def test_create_item(self):
        with TestClient(app) as client:
            item_data = {
                "title": "UCA Textbook",
                "description": "Calculus textbook in good condition",
                "price": 45.50,
                "images": ["http://example.com/book.jpg"],
                "image_positions": [{"x": 0.4, "y": -0.25}],
                "category": "Textbooks",
            }
            response = client.post(
                "/api/v1/items",
                headers={"Authorization": "Bearer mock-token"},
                json=item_data,
            )
            self.assertEqual(response.status_code, 201)
            data = response.json()
            self.assertEqual(data["title"], "UCA Textbook")
            self.assertEqual(float(data["price"]), 45.50)
            self.assertEqual(data["images"], ["http://example.com/book.jpg"])
            self.assertEqual(data["image_positions"], [{"x": 0.4, "y": -0.25}])
            self.assertEqual(data["category"], "Textbooks")
            self.assertEqual(data["status"], "active")

    def test_create_item_invalid_price(self):
        with TestClient(app) as client:
            item_data = {"title": "Invalid Price Item", "price": -10.00, "images": []}
            response = client.post(
                "/api/v1/items",
                headers={"Authorization": "Bearer mock-token"},
                json=item_data,
            )
            self.assertEqual(response.status_code, 422)

    def test_create_item_rejects_more_than_ten_images(self):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/items",
                headers={"Authorization": "Bearer mock-token"},
                json={
                    "title": "Too many photos",
                    "price": 10.00,
                    "images": [f"http://example.com/{index}.jpg" for index in range(11)],
                },
            )
            self.assertEqual(response.status_code, 422)

    async def test_get_item(self):
        async with TestingSessionLocal() as session:
            item = Item(
                seller_id=mock_user.id,
                title="Test Item",
                description="Test Desc",
                price=10.00,
                status=ItemStatus.active,
                images=[],
            )
            session.add(item)
            await session.commit()
            item_id = item.id

        with TestClient(app) as client:
            response = client.get(f"/api/v1/items/{item_id}")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["title"], "Test Item")

    async def test_get_legacy_item_with_more_than_ten_images(self):
        async with TestingSessionLocal() as session:
            item = Item(
                seller_id=mock_user.id,
                title="Legacy Item",
                price=10.00,
                status=ItemStatus.active,
                images=[f"http://example.com/{index}.jpg" for index in range(16)],
            )
            session.add(item)
            await session.commit()
            item_id = item.id

        with TestClient(app) as client:
            response = client.get(f"/api/v1/items/{item_id}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()["images"]), 16)

    async def test_update_item_by_owner(self):
        async with TestingSessionLocal() as session:
            item = Item(seller_id=mock_user.id, title="Test Item", price=10.00, status=ItemStatus.active, images=[])
            session.add(item)
            await session.commit()
            item_id = item.id

        with TestClient(app) as client:
            response = client.put(
                f"/api/v1/items/{item_id}",
                headers={"Authorization": "Bearer mock-token"},
                json={"title": "Updated Title", "price": 15.00, "category": "Electronics"},
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["title"], "Updated Title")
            self.assertEqual(float(data["price"]), 15.00)
            self.assertEqual(data["category"], "Electronics")

    async def test_update_item_by_non_owner(self):
        async with TestingSessionLocal() as session:
            other_user = Profile(
                auth_id="other-uid", email="other@ucentralasia.org", full_name="Other Student", items=[]
            )
            session.add(other_user)
            await session.commit()

            item = Item(
                seller_id=other_user.id, title="Other User Item", price=20.00, status=ItemStatus.active, images=[]
            )
            session.add(item)
            await session.commit()
            item_id = item.id

        with TestClient(app) as client:
            response = client.put(
                f"/api/v1/items/{item_id}",
                headers={"Authorization": "Bearer mock-token"},
                json={"title": "Hack Title"},
            )
            self.assertEqual(response.status_code, 403)

    async def test_delete_item_by_owner(self):
        async with TestingSessionLocal() as session:
            item = Item(
                seller_id=mock_user.id, title="Disposable Item", price=10.00, status=ItemStatus.active, images=[]
            )
            session.add(item)
            await session.commit()
            item_id = item.id

        with TestClient(app) as client:
            response = client.delete(
                f"/api/v1/items/{item_id}",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(response.status_code, 204)

        async with TestingSessionLocal() as session:
            self.assertIsNone(await session.get(Item, item_id))

    async def test_admin_can_delete_another_users_item(self):
        global mock_user
        async with TestingSessionLocal() as session:
            owner = Profile(
                auth_id="listing-owner",
                email="listing.owner@ucentralasia.org",
                full_name="Listing Owner",
                items=[],
            )
            admin = Profile(
                auth_id="marketplace-admin",
                email="uca_marketplace_admin@admin.com",
                full_name="Marketplace Admin",
                items=[],
            )
            session.add_all([owner, admin])
            await session.flush()
            item = Item(
                seller_id=owner.id,
                title="Moderated Item",
                price=10.00,
                status=ItemStatus.active,
                images=[],
            )
            session.add(item)
            await session.commit()
            item_id = item.id
            mock_user = admin

        with TestClient(app) as client:
            response = client.delete(
                f"/api/v1/items/{item_id}",
                headers={"Authorization": "Bearer mock-token"},
            )
        self.assertEqual(response.status_code, 204, response.text)
        async with TestingSessionLocal() as session:
            self.assertIsNone(await session.get(Item, item_id))

    async def test_delete_listing_preserves_chat_and_marks_its_photo(self):
        await self._check_chat_after_listing_deletion(reused_for_another_item=False)

    async def test_delete_old_listing_marks_photo_in_reused_chat(self):
        await self._check_chat_after_listing_deletion(reused_for_another_item=True)

    async def _check_chat_after_listing_deletion(self, *, reused_for_another_item):
        photo = "https://marketplace.example.com/storage/marketplace/items/deleted.png"
        other_photo = "https://marketplace.example.com/storage/marketplace/items/retained.png"
        async with TestingSessionLocal() as session:
            buyer = Profile(auth_id="chat-buyer", email="buyer@ucentralasia.org", full_name="Buyer")
            session.add(buyer)
            await session.flush()
            item = Item(seller_id=mock_user.id, title="Delete me", price=10, images=[photo])
            other_item = Item(seller_id=mock_user.id, title="Keep me", price=20, images=[other_photo])
            session.add_all([item, other_item])
            await session.flush()
            room = ChatRoom(
                item_id=other_item.id if reused_for_another_item else item.id,
                buyer_id=buyer.id,
                seller_id=mock_user.id,
            )
            session.add(room)
            await session.flush()
            messages = [
                Message(room_id=room.id, sender_id=buyer.id, text="Keep this text"),
                Message(room_id=room.id, sender_id=mock_user.id, text="Other photo", image_url=other_photo),
                Message(room_id=room.id, sender_id=buyer.id, text="Photo question", image_url=photo),
            ]
            for index, message in enumerate(messages):
                message.created_at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=index)
            session.add_all(messages)
            await session.commit()
            item_id, room_id, other_id = item.id, room.id, other_item.id

        with TestClient(app) as client:
            with patch("app.core.listings.delete_images_from_storage", new_callable=AsyncMock) as delete_images:
                response = client.delete(f"/api/v1/items/{item_id}")
                self.assertEqual(response.status_code, 204, response.text)
                delete_images.assert_awaited_once_with([photo])
            self.assertEqual(client.get(f"/api/v1/items/{item_id}").status_code, 404)
            rooms = client.get("/api/v1/chats").json()
            self.assertEqual(len(rooms), 1)
            self.assertEqual(rooms[0]["id"], str(room_id))
            self.assertEqual(rooms[0]["item_id"], str(other_id) if reused_for_another_item else None)
            self.assertEqual(rooms[0]["item"] is None, not reused_for_another_item)
            self.assertTrue(rooms[0]["last_message"]["image_deleted"])
            self.assertIsNone(rooms[0]["last_message"]["image_url"])

            # Both participants retain their history.
            app.dependency_overrides[get_current_user] = lambda: buyer
            history = client.get(f"/api/v1/chats/{room_id}/messages")
            self.assertEqual(history.status_code, 200, history.text)
            by_text = {message["text"]: message for message in history.json()}
            self.assertEqual(len(by_text), 3)
            self.assertTrue(by_text["Photo question"]["image_deleted"])
            self.assertIsNone(by_text["Photo question"]["image_url"])
            self.assertFalse(by_text["Other photo"]["image_deleted"])
            self.assertEqual(by_text["Other photo"]["image_url"], other_photo)
            self.assertFalse(by_text["Keep this text"]["image_deleted"])
            self.assertEqual(client.get("/api/v1/chats").json()[0]["id"], str(room_id))

        async with TestingSessionLocal() as session:
            self.assertIsNotNone(await session.get(ChatRoom, room_id))
            self.assertIsNone(await session.get(Item, item_id))
            self.assertIsNotNone(await session.get(Item, other_id))

    async def test_list_items_search_filter_pagination(self):
        async with TestingSessionLocal() as session:
            item1 = Item(
                seller_id=mock_user.id,
                title="Apple MacBook",
                description="M1 chip laptop, 8GB RAM",
                price=800.00,
                status=ItemStatus.active,
                images=[],
                category="Electronics",
            )
            item2 = Item(
                seller_id=mock_user.id,
                title="Google Pixel Phone",
                description="Good camera phone",
                price=400.00,
                status=ItemStatus.active,
                images=[],
                category="Electronics",
            )
            item3 = Item(
                seller_id=mock_user.id,
                title="Cheap Apple iPhone",
                description="Used phone",
                price=200.00,
                status=ItemStatus.active,
                images=[],
                category="Mobile",
            )
            item4 = Item(
                seller_id=mock_user.id,
                title="Sold Laptop",
                description="Already sold",
                price=500.00,
                status=ItemStatus.sold,
                images=[],
                category="Electronics",
            )
            session.add_all([item1, item2, item3, item4])
            await session.commit()

        with TestClient(app) as client:
            # 1. Test basic listing (should only return active items)
            response = client.get("/api/v1/items")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(len(data), 3)

            # 2. Test search filter (case-insensitive) using q
            response = client.get("/api/v1/items?q=apple")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(len(data), 2)
            titles = {item["title"] for item in data}
            self.assertIn("Apple MacBook", titles)
            self.assertIn("Cheap Apple iPhone", titles)

            # 3. Test filter by category
            response = client.get("/api/v1/items?category=Electronics")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(len(data), 2)
            titles = {item["title"] for item in data}
            self.assertIn("Apple MacBook", titles)
            self.assertIn("Google Pixel Phone", titles)

            # 4. Test price range filter using price_min and price_max
            response = client.get("/api/v1/items?price_min=300&price_max=900")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(len(data), 2)
            titles = {item["title"] for item in data}
            self.assertIn("Apple MacBook", titles)
            self.assertIn("Google Pixel Phone", titles)

            # 5. Test price range filter using min_price and max_price
            response = client.get("/api/v1/items?min_price=300&max_price=900")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(len(data), 2)

            # 6. Test sorting by price
            response = client.get("/api/v1/items?sort_by=price_asc")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(float(data[0]["price"]), 200.00)
            self.assertEqual(float(data[1]["price"]), 400.00)
            self.assertEqual(float(data[2]["price"]), 800.00)

            # 7. Test pagination
            response = client.get("/api/v1/items?limit=2&offset=1&sort_by=price_asc")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(len(data), 2)
            self.assertEqual(float(data[0]["price"]), 400.00)
            self.assertEqual(float(data[1]["price"]), 800.00)

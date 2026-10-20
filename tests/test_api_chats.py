import asyncio
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import ChatRoom, Item, ItemStatus, Message, Profile
from app.db.session import get_db
from app.main import app
from tests.db_helper import TestingSessionLocal, engine, override_get_db

# Mock global users & item
mock_buyer = None
mock_seller = None
mock_item = None


async def override_get_current_user():
    return mock_buyer


class TestApiChats(unittest.TestCase):
    def setUp(self):
        # Mount overrides
        app.dependency_overrides[get_current_user] = override_get_current_user
        app.dependency_overrides[get_db] = override_get_db

        # Clean up database file if exists to ensure a clean database state
        if os.path.exists("./test.db"):
            try:
                os.remove("./test.db")
            except Exception:
                pass
        asyncio.run(self.asyncSetUp())

    def tearDown(self):
        app.dependency_overrides.clear()
        asyncio.run(self.asyncTearDown())

    async def asyncSetUp(self):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        global mock_buyer, mock_seller, mock_item
        async with TestingSessionLocal() as session:
            mock_buyer = Profile(
                auth_id="mock-buyer-uid", email="buyer@ucentralasia.org", full_name="Buyer Student", items=[]
            )
            mock_seller = Profile(
                auth_id="mock-seller-uid", email="seller@ucentralasia.org", full_name="Seller Student", items=[]
            )
            session.add_all([mock_buyer, mock_seller])
            await session.commit()

            mock_item = Item(
                seller_id=mock_seller.id,
                title="Engineering Textbook",
                description="Like new",
                price=50.00,
                status=ItemStatus.active,
                images=[],
            )
            session.add(mock_item)
            await session.commit()

            # Eager load mock_buyer items
            res = await session.execute(
                select(Profile).where(Profile.id == mock_buyer.id).options(selectinload(Profile.items))
            )
            mock_buyer = res.scalars().first()

    async def asyncTearDown(self):
        await asyncio.sleep(0.5)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
        except Exception:
            # The websocket test's background portal can still be tearing
            # down here and race this connection with a CancelledError.
            # Harmless: engine.dispose() below destroys the :memory: DB
            # outright, so a skipped drop_all doesn't leak state to the
            # next test either way.
            pass
        await engine.dispose()

    def test_create_and_list_chat_rooms(self):
        with TestClient(app) as client:
            # 1. Create a chat room
            response = client.post(
                "/api/v1/chats", headers={"Authorization": "Bearer mock-token"}, json={"item_id": str(mock_item.id)}
            )
            self.assertEqual(response.status_code, 201)
            data = response.json()
            self.assertEqual(data["buyer_id"], str(mock_buyer.id))
            self.assertEqual(data["seller_id"], str(mock_seller.id))
            self.assertEqual(data["item_id"], str(mock_item.id))
            room_id = data["id"]

            # 2. List chat rooms
            response = client.get("/api/v1/chats", headers={"Authorization": "Bearer mock-token"})
            self.assertEqual(response.status_code, 200)
            rooms_list = response.json()
            self.assertEqual(len(rooms_list), 1)
            self.assertEqual(rooms_list[0]["id"], room_id)

    def test_create_chat_room_with_initial_message(self):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/chats",
                headers={"Authorization": "Bearer mock-token"},
                json={"item_id": str(mock_item.id), "initial_message": "Hello, is this still available?"},
            )
            self.assertEqual(response.status_code, 201)
            data = response.json()
            self.assertIsNotNone(data["last_message"])
            self.assertEqual(data["last_message"]["text"], "Hello, is this still available?")
            self.assertEqual(data["last_message"]["sender_id"], str(mock_buyer.id))

    def test_chat_rooms_are_ordered_by_latest_message(self):
        async def setup_data():
            async with TestingSessionLocal() as session:
                second_item = Item(
                    seller_id=mock_seller.id,
                    title="Second Item",
                    price=25.00,
                    status=ItemStatus.active,
                    images=[],
                )
                session.add(second_item)
                await session.commit()

                older_room = ChatRoom(item_id=mock_item.id, buyer_id=mock_buyer.id, seller_id=mock_seller.id)
                newer_room = ChatRoom(item_id=second_item.id, buyer_id=mock_buyer.id, seller_id=mock_seller.id)
                session.add_all([older_room, newer_room])
                await session.commit()

                now = datetime.now(timezone.utc)
                session.add_all(
                    [
                        Message(
                            room_id=older_room.id,
                            sender_id=mock_seller.id,
                            text="Older",
                            created_at=now - timedelta(minutes=2),
                        ),
                        Message(
                            room_id=newer_room.id,
                            sender_id=mock_seller.id,
                            text="Newest",
                            created_at=now,
                        ),
                    ]
                )
                await session.commit()

        asyncio.run(setup_data())

        with TestClient(app) as client:
            response = client.get("/api/v1/chats", headers={"Authorization": "Bearer mock-token"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual([room["last_message"]["text"] for room in response.json()], ["Newest", "Older"])

            newest_room_id = response.json()[0]["id"]
            read_response = client.post(
                f"/api/v1/chats/{newest_room_id}/read",
                headers={"Authorization": "Bearer mock-token"},
            )
            self.assertEqual(read_response.status_code, 204)

            response = client.get("/api/v1/chats", headers={"Authorization": "Bearer mock-token"})
            self.assertEqual([room["last_message"]["text"] for room in response.json()], ["Older", "Newest"])

    def test_get_chat_history(self):
        # Create a room and some messages inside an async context run synchronously
        async def setup_data():
            async with TestingSessionLocal() as session:
                room = ChatRoom(item_id=mock_item.id, buyer_id=mock_buyer.id, seller_id=mock_seller.id)
                session.add(room)
                await session.commit()
                room_id = room.id

                msg1 = Message(room_id=room_id, sender_id=mock_buyer.id, text="Hi, is this available?")
                msg2 = Message(room_id=room_id, sender_id=mock_seller.id, text="Yes, it is!")
                session.add_all([msg1, msg2])
                await session.commit()
                return room_id

        room_id = asyncio.run(setup_data())

        with TestClient(app) as client:
            rooms_response = client.get("/api/v1/chats", headers={"Authorization": "Bearer mock-token"})
            self.assertEqual(rooms_response.json()[0]["unread_count"], 1)

            response = client.get(f"/api/v1/chats/{room_id}/messages", headers={"Authorization": "Bearer mock-token"})
            self.assertEqual(response.status_code, 200)
            messages = response.json()
            self.assertEqual(len(messages), 2)
            self.assertEqual(messages[0]["text"], "Hi, is this available?")
            self.assertEqual(messages[1]["text"], "Yes, it is!")

            rooms_response = client.get("/api/v1/chats", headers={"Authorization": "Bearer mock-token"})
            self.assertEqual(rooms_response.json()[0]["unread_count"], 0)

    @patch("app.core.security.verify_token")
    def test_websocket_messaging_after_listing_deletion(self, mock_verify):
        mock_verify.return_value = {"uid": mock_buyer.auth_id}
        with TestClient(app) as client:
            response = client.post("/api/v1/chats", json={"item_id": str(mock_item.id)})
            self.assertEqual(response.status_code, 201, response.text)
            room_id = response.json()["id"]
            app.dependency_overrides[get_current_user] = lambda: mock_seller
            self.assertEqual(client.delete(f"/api/v1/items/{mock_item.id}").status_code, 204)
            with client.websocket_connect(f"/api/v1/chats/{room_id}/ws?token=mock-token") as websocket:
                websocket.send_json({"text": "Still here after deletion"})
                message = websocket.receive_json()
                self.assertEqual(message["text"], "Still here after deletion")
                self.assertEqual(message["room_id"], room_id)

    @patch("app.core.security.verify_token")
    def test_websocket_messaging(self, mock_verify):
        # Mock token payload
        mock_verify.return_value = {"uid": "mock-buyer-uid", "email": "buyer@ucentralasia.org"}

        with TestClient(app) as client:
            # Create chat room
            response = client.post(
                "/api/v1/chats", headers={"Authorization": "Bearer mock-token"}, json={"item_id": str(mock_item.id)}
            )
            self.assertEqual(response.status_code, 201)
            room_id = response.json()["id"]

            # Connect to WebSocket
            with client.websocket_connect(f"/api/v1/chats/{room_id}/ws?token=mock-token") as websocket:
                websocket.send_text("Hello Seller!")

                # WebSocket should broadcast back the JSON response
                broadcast_data = websocket.receive_text()
                message = json.loads(broadcast_data)
                self.assertEqual(message["text"], "Hello Seller!")
                self.assertEqual(message["sender_id"], str(mock_buyer.id))
                self.assertEqual(message["room_id"], room_id)

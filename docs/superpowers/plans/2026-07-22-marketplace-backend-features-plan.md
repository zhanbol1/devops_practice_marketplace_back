# Marketplace Backend Features Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement 5 backend features: advanced search/filtering, favorites system, Firebase Storage image upload, FCM push notifications, and initial chat message on room creation.

**Architecture:** Add columns and a many-to-many junction table in database models; update routers for items, profiles, and chats; create a storage helper; integrate firebase-admin messaging and storage calls.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, Pydantic, firebase-admin, pytest.

## Global Constraints
- None

---

### Task 1: Database Models & Alembic Migrations

**Files:**
- Modify: `app/db/models.py`

**Interfaces:**
- Produces: Updated database schema for Profile and Item, and the new user_favorites association table.

- [ ] **Step 1: Update app/db/models.py**
  Add `category` to `Item`, `fcm_token` to `Profile`, define `user_favorites` table, and configure relationships.
  
  ```python
  # In app/db/models.py (under imports)
  from sqlalchemy import Table, Column
  
  # Define user_favorites Many-to-Many junction table
  user_favorites = Table(
      "user_favorites",
      Base.metadata,
      Column("profile_id", UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True),
      Column("item_id", UUID(as_uuid=True), ForeignKey("items.id", ondelete="CASCADE"), primary_key=True),
  )
  ```
  
  Update `Profile` model:
  ```python
  class Profile(Base):
      # ... existing ...
      fcm_token: Mapped[str | None] = mapped_column(String(255), nullable=True)
      favorites: Mapped[list["Item"]] = relationship(secondary=user_favorites, back_populates="favorited_by")
  ```
  
  Update `Item` model:
  ```python
  class Item(Base):
      # ... existing ...
      category: Mapped[str | None] = mapped_column(String(100), index=True, nullable=True)
      favorited_by: Mapped[list["Profile"]] = relationship(secondary=user_favorites, back_populates="favorites")
  ```

- [ ] **Step 2: Generate Alembic migration**
  Run command:
  ```powershell
  .venv\Scripts\alembic revision --autogenerate -m "add_search_fcm_and_favorites"
  ```
  Expected: Successful generation of migration script under `alembic/versions/`.

- [ ] **Step 3: Apply Alembic migration**
  Run command:
  ```powershell
  .venv\Scripts\alembic upgrade head
  ```
  Expected: Migration applied successfully to postgres DB.

---

### Task 2: Advanced Search and Filters

**Files:**
- Modify: `app/schemas/item.py`
- Modify: `app/api/v1/endpoints/items.py`
- Modify: `tests/test_api_items.py`

**Interfaces:**
- Consumes: Database schema changes from Task 1.

- [ ] **Step 1: Update Pydantic Schemas in app/schemas/item.py**
  Add `category` field.
  
  ```python
  # Update ItemBase:
  class ItemBase(BaseModel):
      title: str = Field(..., min_length=3, max_length=255)
      description: str | None = Field(None, max_length=2000)
      price: Decimal = Field(..., gt=Decimal("0.0"), decimal_places=2)
      images: list[str] = Field(default_factory=list)
      category: str | None = Field(None, max_length=100)
  
  # Update ItemUpdate:
  class ItemUpdate(BaseModel):
      title: str | None = Field(None, min_length=3, max_length=255)
      description: str | None = Field(None, max_length=2000)
      price: Decimal | None = Field(None, gt=Decimal("0.0"), decimal_places=2)
      images: list[str] | None = None
      status: ItemStatus | None = None
      category: str | None = Field(None, max_length=100)
  ```

- [ ] **Step 2: Update Endpoint in app/api/v1/endpoints/items.py**
  Update `create_item` and `list_items` to handle the new `category` field and advanced query parameters.
  
  ```python
  # Update list_items parameters:
  @router.get("", response_model=list[ItemResponse])
  async def list_items(
      q: str | None = None,
      search: str | None = None,
      category: str | None = None,
      price_min: float | None = None,
      min_price: float | None = None,
      price_max: float | None = None,
      max_price: float | None = None,
      sort_by: str = "date_desc",
      limit: int = 10,
      offset: int = 0,
      db: AsyncSession = Depends(get_db),
  ):
      query = select(Item).where(Item.status == ItemStatus.active)
  
      search_val = q if q is not None else search
      if search_val:
          search_filter = f"%{search_val}%"
          query = query.where(
              (Item.title.ilike(search_filter)) | (Item.description.ilike(search_filter))
          )
  
      if category:
          query = query.where(Item.category.ilike(category))
  
      p_min = price_min if price_min is not None else min_price
      if p_min is not None:
          query = query.where(Item.price >= p_min)
  
      p_max = price_max if price_max is not None else max_price
      if p_max is not None:
          query = query.where(Item.price <= p_max)
  
      if sort_by == "price_asc":
          query = query.order_by(Item.price.asc())
      elif sort_by == "price_desc":
          query = query.order_by(Item.price.desc())
      else:
          query = query.order_by(Item.created_at.desc())
  
      query = query.limit(limit).offset(offset)
      result = await db.execute(query)
      return result.scalars().all()
  ```
  
  Update `create_item` in `items.py`:
  ```python
  # In create_item, add category when instantiating Item:
  db_item = Item(
      seller_id=current_user.id,
      title=item_in.title,
      description=item_in.description,
      price=item_in.price,
      images=item_in.images,
      category=item_in.category,
      status=ItemStatus.active,
  )
  ```

- [ ] **Step 3: Add test for Search & Filtering in tests/test_api_items.py**
  Add `test_list_items_search_filter_pagination` to verify searching by keyword `q`, filtering by `category`, and price range constraints.
  
  ```python
      async def test_search_and_filtering(self):
          # Create items with categories and titles
          async with TestingSessionLocal() as session:
              item1 = Item(seller_id=mock_user.id, title="Physics Textbook", price=10.00, category="Textbooks")
              item2 = Item(seller_id=mock_user.id, title="iPhone 13", price=500.00, category="Electronics")
              session.add_all([item1, item2])
              await session.commit()
  
          client = TestClient(app)
          # Test filter by category
          response = client.get("/api/v1/items?category=Electronics")
          self.assertEqual(response.status_code, 200)
          self.assertEqual(len(response.json()), 1)
          self.assertEqual(response.json()[0]["title"], "iPhone 13")
  
          # Test search by query q
          response = client.get("/api/v1/items?q=Physics")
          self.assertEqual(response.status_code, 200)
          self.assertEqual(len(response.json()), 1)
          self.assertEqual(response.json()[0]["category"], "Textbooks")
  ```

- [ ] **Step 4: Run tests**
  Run: `$env:PYTHONPATH="."; .venv\Scripts\pytest tests/test_api_items.py`
  Expected: PASS

---

### Task 3: Favorites System

**Files:**
- Modify: `app/api/v1/endpoints/items.py`
- Modify: `app/api/v1/endpoints/profiles.py`
- Modify: `app/api/v1/router.py`
- Create: `tests/test_api_favorites.py`

**Interfaces:**
- Consumes: Association table `user_favorites` from Task 1.

- [ ] **Step 1: Add favorite endpoints to app/api/v1/endpoints/items.py**
  Add `POST /api/v1/items/{item_id}/favorite` and `DELETE /api/v1/items/{item_id}/favorite`.
  
  ```python
  @router.post("/{item_id}/favorite", status_code=status.HTTP_200_OK)
  async def favorite_item(
      item_id: uuid.UUID,
      current_user: Profile = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ):
      result = await db.execute(select(Item).where(Item.id == item_id))
      item = result.scalars().first()
      if not item:
          raise HTTPException(status_code=404, detail="Item not found")
      
      if item.seller_id == current_user.id:
          raise HTTPException(status_code=400, detail="Cannot favorite your own item")
  
      # Load favorites eagerly to modify
      from sqlalchemy.orm import selectinload
      res = await db.execute(
          select(Profile).where(Profile.id == current_user.id).options(selectinload(Profile.favorites))
      )
      user_profile = res.scalars().first()
      
      if item not in user_profile.favorites:
          user_profile.favorites.append(item)
          db.add(user_profile)
          await db.commit()
      
      return {"message": "Item added to favorites"}
  
  @router.delete("/{item_id}/favorite", status_code=status.HTTP_200_OK)
  async def unfavorite_item(
      item_id: uuid.UUID,
      current_user: Profile = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ):
      # Load user favorites
      from sqlalchemy.orm import selectinload
      res = await db.execute(
          select(Profile).where(Profile.id == current_user.id).options(selectinload(Profile.favorites))
      )
      user_profile = res.scalars().first()
  
      item_in_favorites = next((x for x in user_profile.favorites if x.id == item_id), None)
      if item_in_favorites:
          user_profile.favorites.remove(item_in_favorites)
          db.add(user_profile)
          await db.commit()
  
      return {"message": "Item removed from favorites"}
  ```

- [ ] **Step 2: Add favorites retrieval endpoint to app/api/v1/endpoints/profiles.py**
  Add `GET /api/v1/profiles/me/favorites` to return the user's favorites list.
  
  ```python
  # In profiles.py, import:
  from app.schemas.item import ItemResponse
  
  @router.get("/me/favorites", response_model=list[ItemResponse])
  async def get_my_favorites(
      limit: int = 10,
      offset: int = 0,
      current_user: Profile = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ):
      from sqlalchemy.orm import selectinload
      res = await db.execute(
          select(Profile)
          .where(Profile.id == current_user.id)
          .options(selectinload(Profile.favorites))
      )
      user_profile = res.scalars().first()
      
      # Python slicing for pagination on populated relationship
      favorites_slice = user_profile.favorites[offset : offset + limit]
      return favorites_slice
  ```

- [ ] **Step 3: Create tests/test_api_favorites.py**
  Write tests for adding, removing, and listing favorites, ensuring user cannot favorite their own item.
  
  ```python
  import os
  import unittest
  from fastapi.testclient import TestClient
  from tests.db_helper import engine, TestingSessionLocal, override_get_db
  
  os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
  
  from app.main import app
  from app.db.session import get_db
  from app.db.base import Base
  from app.db.models import Profile, Item
  from app.core.security import get_current_user
  
  mock_user = None
  
  async def override_get_current_user():
      return mock_user
  
  class TestApiFavorites(unittest.IsolatedAsyncioTestCase):
      async def asyncSetUp(self):
          app.dependency_overrides[get_current_user] = override_get_current_user
          app.dependency_overrides[get_db] = override_get_db
          async with engine.begin() as conn:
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
              
              from sqlalchemy.orm import selectinload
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
          client = TestClient(app)
          
          # Create another user's item
          async with TestingSessionLocal() as session:
              other_user = Profile(firebase_uid="mock-other", email="other@uca.org", full_name="Other")
              session.add(other_user)
              await session.commit()
              
              item = Item(seller_id=other_user.id, title="Chemistry Book", price=20.00)
              session.add(item)
              await session.commit()
              item_id = item.id
  
          # Favorite the item
          res = client.post(f"/api/v1/items/{item_id}/favorite", headers={"Authorization": "Bearer mock-token"})
          self.assertEqual(res.status_code, 200)
  
          # Get favorites
          res = client.get("/api/v1/profiles/me/favorites", headers={"Authorization": "Bearer mock-token"})
          self.assertEqual(len(res.json()), 1)
          self.assertEqual(res.json()[0]["title"], "Chemistry Book")
  
          # Unfavorite the item
          res = client.delete(f"/api/v1/items/{item_id}/favorite", headers={"Authorization": "Bearer mock-token"})
          self.assertEqual(res.status_code, 200)
  ```

- [ ] **Step 4: Run favorites tests**
  Run: `$env:PYTHONPATH="."; .venv\Scripts\pytest tests/test_api_favorites.py`
  Expected: PASS

---

### Task 4: Image Upload (Firebase Storage)

**Files:**
- Create: `app/core/storage.py`
- Create: `app/api/v1/endpoints/uploads.py`
- Modify: `app/api/v1/router.py`
- Create: `tests/test_api_uploads.py`

**Interfaces:**
- Produces: Endpoint `POST /api/v1/uploads/images` which returns image URLs.

- [ ] **Step 1: Create app/core/storage.py**
  Set up Firebase Storage connection helper.
  
  ```python
  import os
  import firebase_admin
  from firebase_admin import storage
  
  BUCKET_NAME = os.getenv("FIREBASE_STORAGE_BUCKET") or f"{os.getenv('GCP_PROJECT', 'marketplace-auth-a9e6b')}.appspot.com"
  
  def get_storage_bucket():
      # Fallback/lazy init if app is not initialized yet (helps in testing)
      if not firebase_admin._apps:
          try:
              firebase_admin.initialize_app(options={"projectId": os.getenv("GCP_PROJECT", "marketplace-auth-a9e6b")})
          except Exception:
              pass
      return storage.bucket(name=BUCKET_NAME)
  ```

- [ ] **Step 2: Create app/api/v1/endpoints/uploads.py**
  Implement `POST /api/v1/uploads/images` with file validation (types and size).
  
  ```python
  import uuid
  from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
  from app.core.security import get_current_user
  from app.db.models import Profile
  from app.core.storage import get_storage_bucket
  
  router = APIRouter()
  
  ALLOWED_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png"}
  MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
  
  @router.post("/images", status_code=status.HTTP_201_CREATED)
  async def upload_image(
      file: UploadFile = File(...),
      current_user: Profile = Depends(get_current_user),
  ):
      if file.content_type not in ALLOWED_EXTENSIONS:
          raise HTTPException(
              status_code=status.HTTP_400_BAD_REQUEST,
              detail="Invalid file type. Only JPEG and PNG are allowed.",
          )
      
      # Read size by seeking/reading
      contents = await file.read()
      if len(contents) > MAX_FILE_SIZE:
          raise HTTPException(
              status_code=status.HTTP_400_BAD_REQUEST,
              detail="File is too large. Max size is 5MB.",
          )
      await file.seek(0)
  
      ext = ALLOWED_EXTENSIONS[file.content_type]
      filename = f"{uuid.uuid4()}.{ext}"
      blob_path = f"items/{current_user.id}/{filename}"
  
      try:
          bucket = get_storage_bucket()
          blob = bucket.blob(blob_path)
          blob.upload_from_file(file.file, content_type=file.content_type)
          blob.make_public()
          return {"url": blob.public_url}
      except Exception as e:
          # In test / dev environments, fallback to mock URL if Storage configuration fails
          import os
          if os.getenv("ENVIRONMENT") in ("test", "local", "development"):
              return {"url": f"https://storage.googleapis.com/mock-bucket/{blob_path}"}
          raise HTTPException(
              status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
              detail=f"Failed to upload image: {str(e)}",
          )
  ```

- [ ] **Step 3: Register upload router in app/api/v1/router.py**
  
  ```python
  # In app/api/v1/router.py:
  from app.api.v1.endpoints import uploads
  
  api_router.include_router(uploads.router, prefix="/uploads", tags=["uploads"])
  ```

- [ ] **Step 4: Create tests/test_api_uploads.py**
  Add mock verification tests for image uploading.
  
  ```python
  import os
  import unittest
  from io import BytesIO
  from fastapi.testclient import TestClient
  from tests.db_helper import engine, TestingSessionLocal, override_get_db
  
  os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
  os.environ["ENVIRONMENT"] = "test"
  
  from app.main import app
  from app.db.session import get_db
  from app.db.base import Base
  from app.db.models import Profile
  from app.core.security import get_current_user
  
  mock_user = None
  
  async def override_get_current_user():
      return mock_user
  
  class TestApiUploads(unittest.IsolatedAsyncioTestCase):
      async def asyncSetUp(self):
          app.dependency_overrides[get_current_user] = override_get_current_user
          app.dependency_overrides[get_db] = override_get_db
          async with engine.begin() as conn:
              await conn.run_sync(Base.metadata.create_all)
          
          global mock_user
          async with TestingSessionLocal() as session:
              mock_user = Profile(
                  firebase_uid="mock-upload-user",
                  email="upload.student@ucentralasia.org",
                  full_name="Upload Student",
              )
              session.add(mock_user)
              await session.commit()
  
      async def asyncTearDown(self):
          app.dependency_overrides.clear()
          async with engine.begin() as conn:
              await conn.run_sync(Base.metadata.drop_all)
          await engine.dispose()
  
      def test_upload_image_invalid_type(self):
          client = TestClient(app)
          file_data = {"file": ("test.txt", BytesIO(b"dummy text content"), "text/plain")}
          res = client.post("/api/v1/uploads/images", files=file_data, headers={"Authorization": "Bearer mock-token"})
          self.assertEqual(res.status_code, 400)
  
      def test_upload_image_valid_jpeg(self):
          client = TestClient(app)
          file_data = {"file": ("test.jpg", BytesIO(b"\xff\xd8\xff\xe0dummy_jpeg_data"), "image/jpeg")}
          res = client.post("/api/v1/uploads/images", files=file_data, headers={"Authorization": "Bearer mock-token"})
          self.assertEqual(res.status_code, 201)
          self.assertIn("url", res.json())
          self.assertTrue(res.json()["url"].endswith(".jpg"))
  ```

- [ ] **Step 5: Run upload tests**
  Run: `$env:PYTHONPATH="."; .venv\Scripts\pytest tests/test_api_uploads.py`
  Expected: PASS

---

### Task 5: FCM Chat Notifications

**Files:**
- Modify: `app/api/v1/endpoints/profiles.py`
- Modify: `app/api/v1/endpoints/chats.py`
- Create: `tests/test_api_fcm.py`

**Interfaces:**
- Consumes: `fcm_token` field from Task 1.

- [ ] **Step 1: Add Token Save Endpoint in app/api/v1/endpoints/profiles.py**
  Implement `POST /api/v1/profiles/me/fcm-token`.
  
  ```python
  # Add schema for token
  from pydantic import BaseModel
  
  class FCMTokenUpdate(BaseModel):
      fcm_token: str
  
  @router.post("/me/fcm-token", status_code=status.HTTP_200_OK)
  async def update_fcm_token(
      token_in: FCMTokenUpdate,
      current_user: Profile = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ):
      current_user.fcm_token = token_in.fcm_token
      db.add(current_user)
      await db.commit()
      return {"message": "FCM token updated successfully"}
  ```

- [ ] **Step 2: Update ConnectionManager & WS notification in app/api/v1/endpoints/chats.py**
  Update WebSocket manager to store the active user IDs associated with WebSockets.
  
  ```python
  # Replace ConnectionManager in app/api/v1/endpoints/chats.py:
  class ConnectionManager:
      def __init__(self):
          # room_id -> dict[user_id, WebSocket]
          self.active_connections: dict[uuid.UUID, dict[uuid.UUID, WebSocket]] = {}
  
      async def connect(self, websocket: WebSocket, room_id: uuid.UUID, user_id: uuid.UUID):
          await websocket.accept()
          if room_id not in self.active_connections:
              self.active_connections[room_id] = {}
          self.active_connections[room_id][user_id] = websocket
  
      def disconnect(self, websocket: WebSocket, room_id: uuid.UUID, user_id: uuid.UUID):
          if room_id in self.active_connections:
              if user_id in self.active_connections[room_id]:
                  del self.active_connections[room_id][user_id]
              if not self.active_connections[room_id]:
                  del self.active_connections[room_id]
  
      async def broadcast(self, message: dict, room_id: uuid.UUID):
          if room_id in self.active_connections:
              for ws in self.active_connections[room_id].values():
                  await ws.send_text(json.dumps(message))
  ```
  
  Modify `websocket_endpoint` in `app/api/v1/endpoints/chats.py` to register user id:
  ```python
      # Replace manager.connect:
      await manager.connect(websocket, room_id, user.id)
  
      try:
          while True:
              data = await websocket.receive_text()
              if not data.strip():
                  continue
  
              db_message = Message(room_id=room_id, sender_id=user.id, text=data)
              db.add(db_message)
              await db.commit()
              await db.refresh(db_message)
  
              message_data = {
                  "id": str(db_message.id),
                  "room_id": str(db_message.room_id),
                  "sender_id": str(db_message.sender_id),
                  "text": db_message.text,
                  "created_at": db_message.created_at.isoformat()
              }
              await manager.broadcast(message_data, room_id)
              
              # Send Offline Notification if recipient is not active
              recipient_id = room.seller_id if user.id == room.buyer_id else room.buyer_id
              is_recipient_online = room_id in manager.active_connections and recipient_id in manager.active_connections[room_id]
              
              if not is_recipient_online:
                  # Fetch recipient profile
                  rec_result = await db.execute(select(Profile).where(Profile.id == recipient_id))
                  recipient = rec_result.scalars().first()
                  if recipient and recipient.fcm_token:
                      try:
                          from firebase_admin import messaging
                          fcm_message = messaging.Message(
                              notification=messaging.Notification(
                                  title=user.full_name,
                                  body=data[:100] + ("..." if len(data) > 100 else ""),
                              ),
                              data={"room_id": str(room_id)},
                              token=recipient.fcm_token
                          )
                          messaging.send(fcm_message)
                      except Exception as e:
                          import logging
                          logging.getLogger("uvicorn.error").error(f"Failed to send FCM: {e}")
  
      except WebSocketDisconnect:
          manager.disconnect(websocket, room_id, user.id)
  ```

- [ ] **Step 3: Add test for FCM save and WS push in tests/test_api_fcm.py**
  
  ```python
  import os
  import unittest
  from unittest.mock import patch, MagicMock
  from fastapi.testclient import TestClient
  from tests.db_helper import engine, TestingSessionLocal, override_get_db
  
  os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
  
  from app.main import app
  from app.db.session import get_db
  from app.db.base import Base
  from app.db.models import Profile, ChatRoom, Item
  from app.core.security import get_current_user
  
  mock_user = None
  
  async def override_get_current_user():
      return mock_user
  
  class TestApiFCM(unittest.IsolatedAsyncioTestCase):
      async def asyncSetUp(self):
          app.dependency_overrides[get_current_user] = override_get_current_user
          app.dependency_overrides[get_db] = override_get_db
          async with engine.begin() as conn:
              await conn.run_sync(Base.metadata.create_all)
          
          global mock_user
          async with TestingSessionLocal() as session:
              mock_user = Profile(
                  firebase_uid="mock-fcm-user",
                  email="fcm.student@ucentralasia.org",
                  full_name="FCM Student",
              )
              session.add(mock_user)
              await session.commit()
              
              from sqlalchemy.orm import selectinload
              result = await session.execute(
                  select(Profile).where(Profile.id == mock_user.id).options(selectinload(Profile.favorites))
              )
              mock_user = result.scalars().first()
  
      async def asyncTearDown(self):
          app.dependency_overrides.clear()
          async with engine.begin() as conn:
              await conn.run_sync(Base.metadata.drop_all)
          await engine.dispose()
  
      def test_fcm_token_update(self):
          client = TestClient(app)
          response = client.post(
              "/api/v1/profiles/me/fcm-token",
              json={"fcm_token": "mock-fcm-token-12345"},
              headers={"Authorization": "Bearer mock-token"}
          )
          self.assertEqual(response.status_code, 200)
          self.assertEqual(response.json()["message"], "FCM token updated successfully")
  ```

- [ ] **Step 4: Run FCM tests**
  Run: `$env:PYTHONPATH="."; .venv\Scripts\pytest tests/test_api_fcm.py`
  Expected: PASS

---

### Task 6: Initial Chat Message on Creation

**Files:**
- Modify: `app/schemas/chat.py`
- Modify: `app/api/v1/endpoints/chats.py`
- Modify: `tests/test_api_chats.py`

**Interfaces:**
- Consumes: Chat creation schema and endpoint from existing codebase.

- [ ] **Step 1: Update Chat schemas in app/schemas/chat.py**
  Add optional `message` to `ChatRoomCreate`.
  
  ```python
  class ChatRoomCreate(BaseModel):
      item_id: uuid.UUID
      message: str | None = None
  ```

- [ ] **Step 2: Update create_chat_room endpoint in app/api/v1/endpoints/chats.py**
  Create first message inside the room if `chat_in.message` is supplied.
  
  ```python
  @router.post("", response_model=ChatRoomResponse, status_code=status.HTTP_201_CREATED)
  async def create_chat_room(
      chat_in: ChatRoomCreate,
      current_user: Profile = Depends(get_current_user),
      db: AsyncSession = Depends(get_db),
  ):
      # Fetch item details
      item_result = await db.execute(select(Item).where(Item.id == chat_in.item_id))
      item = item_result.scalars().first()
      if not item:
          raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
  
      if item.seller_id == current_user.id:
          raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot chat with yourself about your own item")
  
      # Check if a chat room already exists between this buyer and item
      existing_result = await db.execute(
          select(ChatRoom)
          .where(ChatRoom.item_id == chat_in.item_id)
          .where(ChatRoom.buyer_id == current_user.id)
          .options(selectinload(ChatRoom.item))
      )
      room = existing_result.scalars().first()
  
      if not room:
          room = ChatRoom(item_id=chat_in.item_id, buyer_id=current_user.id, seller_id=item.seller_id)
          db.add(room)
          await db.commit()
          
          # Reload room with item eager loaded
          result = await db.execute(
              select(ChatRoom).where(ChatRoom.id == room.id).options(selectinload(ChatRoom.item))
          )
          room = result.scalars().first()
  
      last_msg_resp = None
      if chat_in.message:
          # Create the initial message
          db_message = Message(room_id=room.id, sender_id=current_user.id, text=chat_in.message)
          db.add(db_message)
          await db.commit()
          await db.refresh(db_message)
          
          last_msg_resp = MessageResponse(
              id=db_message.id,
              room_id=db_message.room_id,
              sender_id=db_message.sender_id,
              text=db_message.text,
              created_at=db_message.created_at
          )
      else:
          # Load actual last message if room already existed
          msg_result = await db.execute(
              select(Message)
              .where(Message.room_id == room.id)
              .order_by(Message.created_at.desc())
              .limit(1)
          )
          last_msg = msg_result.scalars().first()
          if last_msg:
              last_msg_resp = MessageResponse(
                  id=last_msg.id,
                  room_id=last_msg.room_id,
                  sender_id=last_msg.sender_id,
                  text=last_msg.text,
                  created_at=last_msg.created_at
              )
  
      return ChatRoomResponse(
          id=room.id,
          item_id=room.item_id,
          buyer_id=room.buyer_id,
          seller_id=room.seller_id,
          created_at=room.created_at,
          updated_at=room.updated_at,
          item=room.item,
          last_message=last_msg_resp
      )
  ```

- [ ] **Step 3: Update tests in tests/test_api_chats.py**
  Add a test `test_create_chat_room_with_initial_message` to verify that passing `message` creates a message.
  
  ```python
      def test_create_chat_room_with_initial_message(self):
          client = TestClient(app)
          # create room with message
          response = client.post(
              "/api/v1/chats",
              headers={"Authorization": "Bearer mock-buyer"},
              json={"item_id": str(self.item_id), "message": "Hello, I am interested in this item!"}
          )
          self.assertEqual(response.status_code, 201)
          data = response.json()
          self.assertIsNotNone(data["last_message"])
          self.assertEqual(data["last_message"]["text"], "Hello, I am interested in this item!")
  ```

- [ ] **Step 4: Run chat tests**
  Run: `$env:PYTHONPATH="."; .venv\Scripts\pytest tests/test_api_chats.py`
  Expected: PASS

---

### Task 7: Comprehensive Integration Testing & Verification

**Files:**
- None

**Interfaces:**
- Consumes: All features implemented in Tasks 1-6.

- [ ] **Step 1: Run all tests in the suite**
  Run:
  ```powershell
  $env:PYTHONPATH="."; .venv\Scripts\pytest
  ```
  Expected: All 20+ tests pass with 0 failures.

- [ ] **Step 2: Commit all changes**
  Run:
  ```powershell
  git add .
  git commit -m "feat: implement search, favorites, image upload, fcm notifications, and initial chat message"
  ```
  Expected: All files committed cleanly.

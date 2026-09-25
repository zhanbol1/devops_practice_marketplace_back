# University Marketplace Backend Feature Set Design

This document details the architectural design and database modifications to implement:
- **Issue #16**: Advanced search and filtering for items
- **Issue #13**: Favorites/watchlist system
- **Issue #12**: Image upload endpoint using Firebase Storage
- **Issue #15**: FCM push notifications for offline users in chat
- **Issue #18**: Sending an initial message when creating a chat room

---

## 1. Database Model Changes

We will modify `app/db/models.py` to add columns, indexes, and relationships.

### Category Field on Items
- Add `category` to `Item`:
  ```python
  category: Mapped[str | None] = mapped_column(String(100), index=True, nullable=True)
  ```
- Adding `index=True` creates the index for fast filtering.

### FCM Token on Profiles
- Add `fcm_token` to `Profile`:
  ```python
  fcm_token: Mapped[str | None] = mapped_column(String(255), nullable=True)
  ```

### Favorites Association Table (Many-to-Many)
- Define `user_favorites` table:
  ```python
  user_favorites = Table(
      "user_favorites",
      Base.metadata,
      Column("profile_id", UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True),
      Column("item_id", UUID(as_uuid=True), ForeignKey("items.id", ondelete="CASCADE"), primary_key=True),
  )
  ```
- Profile Model changes:
  ```python
  favorites: Mapped[list["Item"]] = relationship(secondary=user_favorites, back_populates="favorited_by")
  ```
- Item Model changes:
  ```python
  favorited_by: Mapped[list["Profile"]] = relationship(secondary=user_favorites, back_populates="favorites")
  ```

---

## 2. Advanced Search & Filtering

Endpoint: `GET /api/v1/items`
File: `app/api/v1/endpoints/items.py`

### Query Parameters
- `q: str | None = None`
- `category: str | None = None`
- `price_min: Decimal | None = None`
- `price_max: Decimal | None = None`
- `sort_by: str | None = "date_desc"` (Options: `price_asc`, `price_desc`, `date_desc`)
- `skip: int = 0`
- `limit: int = 100`

### SQLAlchemy Implementation
We dynamically build the query:
```python
query = select(Item).where(Item.status == ItemStatus.active)

if q:
    query = query.where(Item.title.ilike(f"%{q}%") | Item.description.ilike(f"%{q}%"))

if category:
    query = query.where(Item.category.ilike(category))

if price_min is not None:
    query = query.where(Item.price >= price_min)

if price_max is not None:
    query = query.where(Item.price <= price_max)

if sort_by == "price_asc":
    query = query.order_by(Item.price.asc())
elif sort_by == "price_desc":
    query = query.order_by(Item.price.desc())
else:
    query = query.order_by(Item.created_at.desc())

query = query.offset(skip).limit(limit)
```

---

## 3. Favorites System

### Endpoints
1. `POST /api/v1/items/{item_id}/favorite`
   - Adds mapping to `user_favorites`.
   - Cannot favorite own item (returns `400 Bad Request`).
2. `DELETE /api/v1/items/{item_id}/favorite`
   - Removes mapping from `user_favorites`.
3. `GET /api/v1/profiles/me/favorites`
   - Returns paginated list of items favorited by current user.

---

## 4. Firebase Storage & Image Upload

### Storage configuration (`app/core/storage.py`)
```python
import os
import firebase_admin
from firebase_admin import storage

BUCKET_NAME = os.getenv("FIREBASE_STORAGE_BUCKET") or f"{os.getenv('GCP_PROJECT', 'marketplace-auth-a9e6b')}.appspot.com"

def get_storage_bucket():
    return storage.bucket(name=BUCKET_NAME)
```

### Router (`app/api/v1/endpoints/uploads.py`)
- Endpoint: `POST /api/v1/uploads/images`
- Check file MIME type (must be `image/jpeg` or `image/png`).
- Validate file size (max 5MB).
- Upload to path `items/{uuid4()}.{ext}`.
- Make blob public and return the `public_url`.
- For tests and environments without valid Firebase credentials, we mock the call and return a placeholder url `https://storage.googleapis.com/.../mock.jpg`.

---

## 5. FCM Chat Push Notifications

### Token Save Endpoint
- `POST /api/v1/profiles/me/fcm-token`
- Request body: `{"fcm_token": "..."}`
- Saves the token to the profile.

### WebSocket Connection Manager Tracking
Track user IDs in addition to WebSockets:
```python
class ConnectionManager:
    def __init__(self):
        # room_id -> dict[user_id, WebSocket]
        self.active_connections: dict[uuid.UUID, dict[uuid.UUID, WebSocket]] = {}
```

### Notification Logic
In WebSocket loop:
1. When message from User A is received, broadcast to any active connections in the room.
2. Determine the recipient (User B) from the database room details.
3. Check if User B is active in `active_connections[room_id]`.
4. If User B is NOT in `active_connections[room_id]`:
   - Retrieve User B's `fcm_token` from DB.
   - If `fcm_token` exists, trigger:
     ```python
     from firebase_admin import messaging
     
     msg = messaging.Message(
         notification=messaging.Notification(
             title=sender_name,
             body=message_text
         ),
         data={"room_id": str(room_id)},
         token=fcm_token
     )
     messaging.send(msg)
     ```
   - Wrap the FCM call in a `try...except` to log failures without disrupting WebSocket functionality.

---

## 6. Initial Chat Message

- Update `ChatRoomCreate` schema to include `message: str | None = None`.
- In `POST /api/v1/chats`:
  - If `message` is provided, insert a `Message` record with the room ID, current user's ID as sender, and the text.
  - Return the `ChatRoomResponse` with the newly created message populated in the `last_message` field.

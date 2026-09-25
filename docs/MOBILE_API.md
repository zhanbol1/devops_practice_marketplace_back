# Mobile API & Architecture Guide

Reference for the mobile client team: endpoints, auth flow, data shapes, and error conventions
exposed by this backend. Two separate services are involved:

1. **FastAPI backend** — the main REST + WebSocket API (`/api/v1/*`).
2. **Firebase Cloud Functions** — email OTP login/signup (separate deployment, not under `/api/v1`).

## 1. Base URLs

| Service | Environment | Base URL |
|---|---|---|
| FastAPI backend | Local dev | `http://localhost:8000` |
| FastAPI backend | Production | (deployed host — see deployment config) |
| Cloud Functions | Local (emulator) | `http://127.0.0.1:5001/<project-id>/us-central1/<function_name>` |
| Cloud Functions | Production | `https://<region>-<project-id>.cloudfunctions.net/<function_name>` |

FastAPI docs are auto-generated at `/docs` (Swagger UI) and `/redoc`. No REST version scheme beyond
the fixed `/api/v1` prefix.

## 2. Authentication flow

Login has no dedicated FastAPI endpoint — it's handled entirely by Firebase:

1. Client calls Cloud Function `send_email_otp` with `{email}`. Email must match the configured
   university domain. Rate-limited (default 5/hour). A 6-digit OTP is emailed via SMTP.
2. Client calls Cloud Function `verify_email_otp` with `{email, otp}`. On success, returns
   `{customToken, email}`.
3. Client signs in with `customToken` via the Firebase client SDK
   (`signInWithCustomToken`), then obtains a Firebase **ID token**.
4. Every authenticated FastAPI request sends `Authorization: Bearer <idToken>`.
   `get_current_user` verifies it via Firebase Admin and auto-creates a `Profile` row on first sight.
5. For the chat **WebSocket**, pass the ID token as a query param: `?token=<idToken>`.

Cloud Functions are **callable functions**, not raw HTTP endpoints — use the Firebase Functions
client SDK (`httpsCallable`) rather than hand-rolled HTTP requests. Request/response bodies are
wrapped by the SDK: POST body `{"data": {...}}`, response `{"result": {...}}`.

Cloud Function errors arrive as `HttpsError` with a `code` (`INVALID_ARGUMENT`,
`RESOURCE_EXHAUSTED`, `PERMISSION_DENIED`, `NOT_FOUND`, `DEADLINE_EXCEEDED`,
`FAILED_PRECONDITION`, `INTERNAL`) and `message`, delivered per SDK convention (not HTTP status
codes).

> Dev-only note: in local/dev/test environments, bearer tokens starting with `mock-` (e.g.
> `mock-buyer`) bypass real Firebase verification. Never present in production.

## 3. Error format (FastAPI)

Standard `HTTPException` JSON:

```json
{ "detail": "Item not found" }
```

Validation errors (422) use the default Pydantic shape:

```json
{ "detail": [{ "loc": ["body", "price"], "msg": "...", "type": "..." }] }
```

Common status codes: `400` bad request (e.g. acting on your own item), `401` missing/invalid
token (`WWW-Authenticate: Bearer` header included), `403` not the owner/participant, `404` not
found, `502`/`503` storage failures.

## 4. Endpoints

All paths below are prefixed with `/api/v1` unless noted otherwise. 🔒 = requires
`Authorization: Bearer <idToken>`.

### Health

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/health` | — | DB connectivity + version info |

### Profiles

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/profiles/me` | 🔒 | Own profile (email, fcm_token, items) |
| PUT | `/profiles/me` | 🔒 | Update `{ full_name }` (2-255 chars) |
| POST | `/profiles/me/fcm-token` | 🔒 | Register push token: `{ fcm_token }` (1-255 chars) |
| GET | `/profiles/me/favorites` | 🔒 | Query: `limit` (1-100, default 10), `offset` → `ItemResponse[]` |
| GET | `/profiles/{user_id}` | — | Public profile (id, full_name, created_at, active items) |

### Items

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/items` | — | List/search active items. Query: `q`/`search`, `category`, `price_min`/`min_price`, `price_max`/`max_price`, `sort_by` (`date_desc`\|`price_asc`\|`price_desc`), `limit` (1-100), `offset` |
| POST | `/items` | 🔒 | Create item. Body: `ItemCreate` → 201 `ItemResponse` |
| GET | `/items/{item_id}` | — | Get one item |
| PUT | `/items/{item_id}` | 🔒 (seller only) | Partial update, any of `ItemUpdate` fields |
| DELETE | `/items/{item_id}` | 🔒 (seller only) | Soft-delete (sets `status=archived`) |
| POST | `/items/{item_id}/favorite` | 🔒 | Add to favorites (400 if own item) |
| DELETE | `/items/{item_id}/favorite` | 🔒 | Remove from favorites |

### Chats

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/chats` | 🔒 | Start/reuse a chat room for an item. Body: `{ item_id, initial_message? }`. 400 if own item. Idempotent per buyer+item. → 201 `ChatRoomResponse` |
| GET | `/chats` | 🔒 | List rooms where user is buyer or seller, each with `last_message` |
| GET | `/chats/{room_id}/messages` | 🔒 (participant) | Query: `limit` (1-100, default 50), `offset`. Oldest→newest |
| WS | `/chats/{room_id}/ws?token=<idToken>` | 🔒 (participant) | Real-time messaging — see §5 |

### Uploads

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/uploads/images` | 🔒 | Multipart field `file`. JPEG/PNG/GIF/WEBP only, ≤5MB. → 201 `{ "url": "..." }` |

## 5. WebSocket chat protocol

`GET wss://<host>/api/v1/chats/{room_id}/ws?token=<idToken>`

- Connection closes with code **1008** if `token` is missing/invalid, or the user isn't a
  participant in the room.
- Client → server: plain text message body (max 5000 chars). Server closes with code **1009** and
  sends `{"error": "..."}` if the limit is exceeded.
- Server → all room connections, on each message: JSON
  ```json
  { "id": "uuid", "room_id": "uuid", "sender_id": "uuid", "text": "...", "created_at": "2026-08-05T12:00:00Z" }
  ```
- If the recipient isn't actively connected to the room and has an `fcm_token` on file, the server
  sends an FCM push: title = sender's `full_name`, body = first 100 chars of the message,
  `data: { room_id, sender_id }`.

## 6. Data shapes (Pydantic schemas)

```ts
ItemStatus = "active" | "sold" | "archived"

ItemBase {
  title: string          // 3-255 chars
  description?: string   // ≤2000 chars
  price: decimal         // >0, 2dp
  images: string[]        // default []
  category?: string       // ≤100 chars
}
ItemCreate extends ItemBase {}
ItemUpdate {                 // all fields optional
  title?, description?, price?, images?, category?, status?: ItemStatus
}
ItemResponse extends ItemBase {
  id: uuid
  seller_id: uuid
  status: ItemStatus
  created_at: datetime
  updated_at: datetime
}

ChatRoomCreate {
  item_id: uuid
  initial_message?: string   // 1-5000 chars
}
MessageResponse {
  id: uuid
  room_id: uuid
  sender_id: uuid
  text: string
  created_at: datetime
}
ChatRoomResponse {
  id: uuid
  item_id: uuid
  buyer_id: uuid
  seller_id: uuid
  created_at: datetime
  updated_at: datetime
  item: ItemResponse
  last_message?: MessageResponse
}

ProfileUpdate { full_name?: string }        // 2-255 chars
FCMTokenUpdate { fcm_token: string }        // 1-255 chars
ProfileResponse {
  id: uuid
  firebase_uid: string
  email: string
  fcm_token?: string
  full_name: string
  created_at: datetime
  updated_at: datetime
  items: ItemResponse[]
}
ProfilePublicResponse {
  id: uuid
  full_name: string
  created_at: datetime
  items: ItemResponse[]   // active only
}
```

All primary keys are UUIDs. `ChatRoom` is unique per `(item_id, buyer_id)`.

## 7. Push notifications

Clients must register their FCM device token via `POST /profiles/me/fcm-token` after login (and
whenever the token refreshes) to receive chat push notifications for messages sent while offline
or not viewing the relevant room.

## 8. Not part of this backend

- No refresh-token or logout endpoint — session state lives entirely in the Firebase client SDK.
- No image CDN/transform endpoints — uploaded image URLs point directly at Firebase Storage.

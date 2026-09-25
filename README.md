# Marketplace Backend (FastAPI & Firebase)

Backend service for University Marketplace application providing FastAPI REST & WebSocket APIs
(Items, Profiles, Chats, Uploads, Favorites) and passwordless Email OTP Authentication using
Firebase Cloud Functions.

---

## 📋 Required Environment Variables


Copy `.env.example` to `.env` and fill in the values before running the app.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | ✅ | — | Async PostgreSQL connection string (`postgresql+psycopg://...`) |
| `ENVIRONMENT` | ✅ | `local` | Runtime environment: `local`, `development`, `production` |
| `DEBUG` | | `false` | Enable debug logging |
| `CORS_ALLOWED_ORIGINS` | | localhost defaults | Comma-separated list of allowed browser origins |
| `GCP_PROJECT` | ✅ | `marketplace-auth-a9e6b` | Google Cloud / Firebase project ID |
| `FIREBASE_STORAGE_BUCKET` | ✅ (prod) | — | Firebase Storage bucket name (e.g. `my-project.appspot.com`) |
| `GCP_STORAGE_BUCKET` | | — | Alternative to `FIREBASE_STORAGE_BUCKET` |
| **Authentication** | | | |
| `ALLOW_AUTH_BYPASS` | | `false` | Set `true` to enable unauthenticated Swagger bypass (dev only, never in production) |
| **Migrations** | | | |
| `RUN_MIGRATIONS_ON_STARTUP` | | `false` | Set `true` to auto-run `alembic upgrade head` on app startup |
| **Firebase Emulators** (local dev only) | | | |
| `FIRESTORE_EMULATOR_HOST` | | — | e.g. `127.0.0.1:8080` |
| `FIREBASE_AUTH_EMULATOR_HOST` | | — | e.g. `127.0.0.1:9099` |
| `STORAGE_EMULATOR_HOST` | | — | e.g. `http://127.0.0.1:9199` |
| `FIREBASE_STORAGE_EMULATOR_HOST` | | — | Same as above (both are set for compatibility) |

> [!WARNING]
> **Never** set `ALLOW_AUTH_BYPASS=true` in production. It creates an unauthenticated admin profile
> and bypasses all Firebase token verification.

> [!IMPORTANT]
> In production, set `RUN_MIGRATIONS_ON_STARTUP=false` (the default). Run migrations via the
> dedicated Cloud Run job: `gcloud run jobs execute migrate-db --region us-central1 --project marketplace-auth-a9e6b --wait`

---

## 🚀 How to Run the Backend (FastAPI API)

### CORS configuration

The API reads browser CORS origins from `CORS_ALLOWED_ORIGINS` as a comma-separated list:

```env
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173
```

When `ENVIRONMENT=production`, the API does not allow wildcard origins with credentials. If no
explicit origins are configured in production, cross-origin browser requests are blocked by default.

### Option 1: Running with Docker Compose (Recommended)

Run the full stack (FastAPI web server + PostgreSQL database) with a single command:

```bash
docker compose up -d --build
```

- **API Documentation (Swagger UI)**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc Documentation**: [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **Health Check Endpoint**: [http://localhost:8000/health](http://localhost:8000/health)

To view logs:
```bash
docker compose logs -f web
```

To stop containers:
```bash
docker compose down
```

---

### Option 2: Running Locally with `uv` & Uvicorn

#### 1. Install dependencies:
```bash
uv sync
```

#### 2. Start PostgreSQL container:
```bash
docker compose -f docker-compose.postgres.yml up -d
```

#### 3. Run Alembic migrations:
```bash
alembic upgrade head
```

#### 4. Launch FastAPI development server:
```bash
uv run uvicorn app.main:app --reload --port 8000
```

#### 5. (Optional) Enable unauthenticated Swagger bypass for local testing:
```env
ALLOW_AUTH_BYPASS=true
```

> Without this flag, every request requires a valid Firebase bearer token or a `mock-*` token (see below).

---

## 🧪 Running Tests

```bash
# PowerShell:
$env:PYTHONPATH="."; uv run pytest

# Linux / macOS:
PYTHONPATH=. uv run pytest
```

CI runs automatically on every push/PR via GitHub Actions (see [`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

---

## 🔐 Local Mock Authentication

In local/development/test environments you can authenticate without a real Firebase token by
sending a `mock-*` bearer token:

| Token | Logs in as | UID |
|---|---|---|
| `mock-buyer` | buyer@ucentralasia.org | `mock-buyer-uid` |
| `mock-seller` | seller@ucentralasia.org | `mock-seller-uid` |
| `mock-admin` | admin@ucentralasia.org | `mock-admin-uid` |
| `mock-<name>` | `<name>`@ucentralasia.org | `mock-<name>-uid` |

For WebSocket connections, pass the token as a query parameter: `?token=mock-buyer`

> [!NOTE]
> Mock profiles are auto-created in the database on first access.

---

## 🧑‍💻 Test Login on the Deployed Backend

The mock `Bearer` tokens above only work when the FastAPI service runs with `ENVIRONMENT=local/development/test`,
which is not the case for the deployed Cloud Run instance. To test the real OTP flow against the deployed
backend without needing a real `@ucentralasia.org` inbox, the deployed Cloud Functions (`send_email_otp` /
`verify_email_otp`) have `TEST_EMAIL_DOMAIN=test.marketplace.dev` configured:

| Field | Value |
|---|---|
| Email | any `<name>@test.marketplace.dev`, e.g. `buyer@test.marketplace.dev`, `seller@test.marketplace.dev` |
| OTP code | always `123456` (no email is actually sent) |

Each distinct `<name>` maps to a separate account, so you can use two different addresses (e.g.
`buyer1@test.marketplace.dev` and `buyer2@test.marketplace.dev`) to exercise buyer/seller flows — including
chat — from two accounts at once.

> [!NOTE]
> `TEST_EMAIL_DOMAIN` is set via `functions/.env.marketplace-auth-a9e6b` and only takes effect after
> `firebase deploy --only functions`. Leave it unset (or redeploy without it) to disable test logins in
> a given environment.

---

## 🛠️ Stack & Key Features

- **FastAPI Core**: Async REST endpoints (`/api/v1/profiles`, `/api/v1/items`, `/api/v1/chats`, `/api/v1/uploads`)
- **Real-time Messaging**: WebSockets (`/api/v1/chats/{room_id}/ws`) with Firebase FCM push notifications for offline users
- **Search & Filtering**: Item keyword search, category filtering, price range, and sorting
- **Favorites System**: Watchlist management for saved items
- **Image Uploads**: Storage integration (Firebase Storage / Cloud Storage) with magic-byte validation
- **Passwordless OTP Auth**: 6-digit verification code via email issuing Firebase Auth Custom Tokens
- **Database & ORM**: PostgreSQL / SQLite (async driver) with SQLAlchemy 2.0 & Alembic migrations

---

## 📂 Project Structure

```text
marketplace-Backend/
├── .github/workflows/
│   └── ci.yml                    # GitHub Actions CI (lint + test)
├── app/
│   ├── api/v1/
│   │   ├── endpoints/
│   │   │   ├── chats.py          # Chat rooms, history & WebSocket messaging
│   │   │   ├── items.py          # Item CRUD, search, filter & favorites
│   │   │   ├── profiles.py       # User profile retrieval, update & FCM token
│   │   │   └── uploads.py        # Image upload endpoint
│   │   └── router.py             # Main v1 API router
│   ├── core/
│   │   ├── security.py           # Firebase Auth token verification & mock bypass
│   │   └── storage.py            # Firebase Storage client & image upload helper
│   ├── db/
│   │   ├── base.py               # Declarative base
│   │   ├── models.py             # Profile, Item, ChatRoom, Message models
│   │   └── session.py            # Async engine & session management
│   └── main.py                   # FastAPI application initialization & lifespan
├── alembic/                      # Database migrations
├── functions/                    # Firebase Cloud Functions (Email OTP)
├── tests/                        # Automated unit & integration tests
├── Dockerfile                    # Container configuration for FastAPI
├── docker-compose.yml            # Docker stack (FastAPI + PostgreSQL)
└── pyproject.toml                # Project configuration & uv lock
```

---

## 💻 Running Local Firebase Emulators (Cloud Functions)

Start Firebase Emulators (Functions: `5001`, Firestore: `8080`, Auth: `9099`, UI: `4000`):

```bash
firebase emulators:start
```

### Request OTP Code (`send_email_otp`):
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:5001/marketplace-auth-a9e6b/us-central1/send_email_otp" `
  -Method POST `
  -ContentType "application/json" `
  -Body '{"data": {"email": "student@ucentralasia.org"}}'
```

### Verify OTP & Receive Custom Token (`verify_email_otp`):
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:5001/marketplace-auth-a9e6b/us-central1/verify_email_otp" `
  -Method POST `
  -ContentType "application/json" `
  -Body '{"data": {"email": "student@ucentralasia.org", "otp": "123456"}}'
```

---

## 🚢 Deployment

### Deploy Cloud Functions:
```bash
firebase deploy --only functions
```

### Build & Deploy Backend to Cloud Run:
```bash
gcloud builds submit --tag gcr.io/marketplace-auth-a9e6b/marketplace-backend --project marketplace-auth-a9e6b
```

### Run Database Migrations (Cloud Run Job):
```bash
gcloud run jobs execute migrate-db --region us-central1 --project marketplace-auth-a9e6b --wait
```

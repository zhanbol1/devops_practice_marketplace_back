# Marketplace Backend

[![Backend CI/CD](https://github.com/zhanbol1/devops_practice_marketplace_back/actions/workflows/ci-cd.yml/badge.svg?branch=test)](https://github.com/zhanbol1/devops_practice_marketplace_back/actions/workflows/ci-cd.yml)

Self-hosted university marketplace API built with FastAPI, PostgreSQL, SeaweedFS
object storage, JWT authentication, and Caddy. UCA users sign in with emailed
one-time codes. The production Compose stack also builds and serves the sibling
Flutter web application.

See [DEPLOYMENT.md](DEPLOYMENT.md) for the complete VPS deployment guide.

## Features and layout

- Listings with image uploads, search, categories, price filters, and sorting
- Favorites, editable profiles and avatars, and public seller profiles
- Listing chats with WebSocket messages, image attachments, and read timestamps
- Permanent listing deletion by the seller or reserved administrator, including
  managed images and related favorites. Chats and messages are preserved, with
  deleted listing photos represented by a deleted-image marker.

| Path | Purpose |
|---|---|
| `app/api/v1/endpoints/` | Authentication, listings, profiles, uploads, and chats |
| `app/core/` | JWT validation, email delivery, and S3 storage |
| `app/db/`, `app/schemas/` | SQLAlchemy models/sessions and API schemas |
| `alembic/` | Versioned database migrations |
| `app/maintenance/` | Cleanup for listings archived by older releases |
| `tests/` | API, database, CORS, and storage tests |

## Production setup

Install Docker Engine with Compose. For source builds, keep both repositories
beside each other; Compose uses `../devops_practice_marketplace_front` as the
frontend build context. Run the following commands from this backend directory.

Copy the environment template and replace every placeholder:

```powershell
Copy-Item .env.example .env
```

Set `DOMAIN` to a hostname without a scheme or path, such as `marketplace.example.com`.
Set `ACME_EMAIL`, database and storage credentials, separate `JWT_SECRET` and
`OTP_SECRET` values, and Resend's `RESEND_API_KEY` and `EMAIL_FROM` using a verified
sender domain. Point the domain's DNS record to the VPS and allow TCP 80 and
TCP/UDP 443, then start the stack; the
one-shot migration container applies database migrations before the API starts:

```powershell
docker compose config --quiet
docker compose up -d --build
```

Before upgrading an existing installation, read the
[migration notes](DEPLOYMENT.md#existing-installations-and-data-migrations):
the migration history includes data resets and an admin password reset.

Open:

- Web application: `https://<DOMAIN>`
- API documentation: `https://<DOMAIN>/docs`
- Health check: `https://<DOMAIN>/health`
- API base: `https://<DOMAIN>/api/v1`

The containers are:

- `caddy`: public HTTPS entry point on ports 80 and 443
- `frontend`: production Flutter web build served by Nginx
- `migrate`: one-shot Alembic migration job
- `web`: FastAPI backend
- `db`: PostgreSQL
- `storage`: SeaweedFS with an S3-compatible API

## Authentication

1. `POST /api/v1/auth/email/request` with
   `{"email":"first.last_2026@ucentralasia.org"}`. A successful request returns
   HTTP 202 with `expires_in`, `resend_after`, and `requires_password`.
2. `POST /api/v1/auth/email/verify` with the same `email` and
   `"code":"123456"` (the actual six-digit code from the email). Successful
   verification returns `access_token`, `token_type`, and `is_new_user` and
   creates a profile automatically on first sign-in.
3. Send `Authorization: Bearer <access_token>` with authenticated REST requests.
   Chat WebSockets use `/api/v1/chats/{room_id}/ws?token=<access_token>`.

Only `@ucentralasia.org` addresses and the reserved
`uca_marketplace_admin@admin.com` account are accepted. The admin request returns
`requires_password: true` without sending email; verification takes the admin
password in the `code` field. When the account is absent or its password hash is
null, the first submitted password becomes its password. Initialize it before
exposing a new or reset installation publicly.

By default, codes expire after 10 minutes, allow five verification attempts,
and can be requested once per 60 seconds, up to five times per hour per email.
The `OTP_*` settings in `.env.example` control these limits. Tokens expire after
`JWT_EXPIRE_MINUTES` (default 1440); there is no refresh or server-side logout
endpoint. The former `/auth/register` and `/auth/login` endpoints are removed.

## Development checks

Use Python 3.12 and `uv`. Install the locked development dependencies, then run
the checks used by CI:

```powershell
uv sync --all-groups --frozen
$env:PYTHONPATH="."
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

API tests use SQLite and replace email/storage dependencies where needed; these
checks do not verify a live PostgreSQL, SeaweedFS, or Resend deployment.

For running the API outside Docker, configure `DATABASE_URL` or the `DB_*`
settings from `app/db/session.py` for a reachable PostgreSQL instance, set the
JWT, OTP, email, and S3 settings, then run:

```powershell
uv run alembic -c alembic.ini upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

The production `.env.example` is a Compose template: `POSTGRES_*` values are
mapped to `DB_*` by Compose, and database/storage ports are not published to the
host. Set `S3_ENDPOINT` and `S3_PUBLIC_URL` explicitly for a direct local run.
Set `CORS_ALLOWED_ORIGINS` to the browser frontend's origin when it differs from
the API origin. Mock tokens are accepted in local/development/test mode; use
`ENVIRONMENT=production` for a publicly accessible API, as Compose does.

Useful Docker commands:

```powershell
docker compose ps
docker compose logs -f web
docker compose down
```

Check the `/health` response body for `status: healthy` and database status
`connected`; a degraded database response also uses HTTP 200.

`.env` is ignored by Git. Template values are placeholders and must never be used
as real credentials.

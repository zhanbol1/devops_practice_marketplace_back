# Marketplace Backend

Self-hosted marketplace API built with FastAPI, PostgreSQL, SeaweedFS object storage, JWT authentication, and Caddy.

## Local setup

Copy the environment template:

```powershell
Copy-Item .env.example .env
```

For local HTTP access, use `DOMAIN=http://localhost` in `.env` (as in the template).
A bare hostname enables Caddy automatic HTTPS and redirects HTTP requests; use your
public hostname without a scheme when configuring production HTTPS.
For Android emulators or physical devices, use `DOMAIN=:80` to accept local
requests addressed to the emulator alias or the computer’s LAN IP. After changing
`DOMAIN`, rerun `docker compose up -d` to recreate Caddy with the new environment.

Start the stack and apply database migrations:

```powershell
docker compose up -d --build
docker compose exec web alembic -c /workspace/alembic.ini upgrade head
```

Open:

- API documentation: <http://localhost/docs>
- Health check: <http://localhost/health>
- API base: <http://localhost/api/v1>

The containers are:

- `caddy`: public entry point on port 80
- `web`: FastAPI backend
- `db`: PostgreSQL
- `storage`: SeaweedFS with an S3-compatible API

## Authentication

- `POST /api/v1/auth/register` with `email`, `password`, and `full_name`
- `POST /api/v1/auth/login` with `email` and `password`
- Use the returned token as `Authorization: Bearer <token>`.

## Development checks

```powershell
$env:PYTHONPATH="."
uv run ruff check .
uv run pytest
```

Useful Docker commands:

```powershell
docker compose ps
docker compose logs -f web
docker compose down
```

`.env` is ignored by Git. The template values are only for local development; replace all credentials before any public deployment.

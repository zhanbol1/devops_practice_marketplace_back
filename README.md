# Marketplace Backend

[![Backend CI/CD](https://github.com/zhanbol1/devops_practice_marketplace_back/actions/workflows/ci-cd.yml/badge.svg?branch=test)](https://github.com/zhanbol1/devops_practice_marketplace_back/actions/workflows/ci-cd.yml)

Self-hosted marketplace API built with FastAPI, PostgreSQL, SeaweedFS object
storage, JWT authentication, and Caddy. The production Compose stack also builds
and serves the sibling Flutter web application.

See [DEPLOYMENT.md](DEPLOYMENT.md) for the complete VPS deployment guide.

## Production setup

Copy the environment template and replace every placeholder:

```powershell
Copy-Item .env.example .env
```

Set `DOMAIN`, `ACME_EMAIL`, and all required credentials. Point the domain's DNS
record to the VPS, then start the stack; the
one-shot migration container applies database migrations before the API starts:

```powershell
docker compose up -d --build
```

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

`.env` is ignored by Git. Template values are placeholders and must never be used
as real credentials.

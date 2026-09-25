# Marketplace Backend

Self-hosted FastAPI marketplace with PostgreSQL, MinIO object storage, JWT authentication, and Caddy HTTPS/reverse proxying.

## Run

Create a `.env` file for production values:

```env
DOMAIN=marketplace.example.com
POSTGRES_PASSWORD=replace-this
JWT_SECRET=replace-with-a-long-random-value
MINIO_ROOT_USER=replace-this
MINIO_ROOT_PASSWORD=replace-this
MINIO_PUBLIC_URL=https://marketplace.example.com/storage
CORS_ALLOWED_ORIGINS=https://marketplace.example.com
ENVIRONMENT=production
```

Start the stack and migrate the database:

```bash
docker compose up -d --build
docker compose exec web alembic -c /workspace/alembic.ini upgrade head
```

Caddy serves the API at `https://$DOMAIN`, including Swagger at `/docs`, and proxies public uploaded objects at `/storage`.

## Authentication

- `POST /api/v1/auth/register` with `email`, `password`, and `full_name`
- `POST /api/v1/auth/login` with `email` and `password`
- Send the returned token as `Authorization: Bearer <token>`.

Passwords are hashed with Argon2. Set `JWT_SECRET` to a strong secret before exposing the service.

## Development

```bash
uv sync
$env:PYTHONPATH="."; uv run pytest
```

The complete local stack uses `docker compose up -d --build`. Defaults are intended only for development.

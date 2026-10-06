# Production deployment on a VPS

This deployment serves the Flutter web application, FastAPI, WebSockets, and
uploaded images from one HTTPS public IP. PostgreSQL and SeaweedFS are reachable
only through the private Docker network.

## Server prerequisites

- A Linux VPS with a static public IPv4 or IPv6 address
- Docker Engine with the Compose plugin
- At least 2 GB RAM and sufficient persistent disk space
- Inbound TCP 80 and TCP/UDP 443 allowed by both the VPS firewall and cloud firewall

Keep the repositories beside each other:

```text
marketplace/
├── devops_practice_marketplace_back/
└── devops_practice_marketplace_front/
```

## Configure

From `devops_practice_marketplace_back`, copy the template and edit it:

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Set the VPS address in `PUBLIC_IP`. `POSTGRES_PASSWORD_URLENCODED` must contain
the percent-encoded form of `POSTGRES_PASSWORD` because it is embedded in a
connection URL. For example, `/` becomes `%2F`, `+` becomes `%2B`, and `=` becomes
`%3D`. Never commit `.env`.

The deployment uses Let's Encrypt's short-lived certificate profile to issue a
publicly trusted certificate directly for the IP address. `ACME_EMAIL` is used
for certificate account notices.

## Deploy

```bash
docker compose config --quiet
docker compose build --pull
docker compose up -d
docker compose ps
docker compose logs --tail=100 migrate web caddy
```

The one-shot `migrate` container applies Alembic migrations before the API is
allowed to start. Open `https://PUBLIC_IP` after Caddy obtains the certificate.

Verify the public service:

```bash
curl --fail --show-error https://PUBLIC_IP/health
```

## Update

Pull both repositories, then run:

```bash
docker compose build --pull
docker compose up -d --remove-orphans
docker compose ps
```

Compose recreates the migration container during an application update. Inspect
its logs if the API does not start:

```bash
docker compose logs migrate web caddy
```

## Back up

Create regular off-server backups of both PostgreSQL and the `storage_data`
volume. A database dump can be created with:

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > marketplace.sql
```

Do not use `docker compose down --volumes` in production; it deletes the named
data volumes. Test restoration before relying on any backup process.

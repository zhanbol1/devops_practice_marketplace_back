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

Set the VPS address in `PUBLIC_IP`. Database connection URLs are constructed by
the application, so `POSTGRES_PASSWORD` may contain arbitrary generated
characters. Never commit `.env`.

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

## Automatic deployment from GitHub Actions

Pushes to the `test` branch run checks, publish the changed backend or frontend
image to GHCR, and then update the VPS over SSH. Add these secrets to the
`production` environment in both GitHub repositories:

- `VPS_HOST`: VPS hostname or IP address
- `VPS_USER`: SSH user that can run Docker Compose
- `VPS_SSH_PRIVATE_KEY`: private key whose public key is authorized on the VPS
- `VPS_HOST_FINGERPRINT`: expected SSH host-key fingerprint, such as
  `SHA256:...`
- `VPS_APP_DIR`: absolute path to `devops_practice_marketplace_back` on the VPS

The backend workflow updates the `migrate` and `web` services, while the
frontend workflow updates the `frontend` service. The workflows serialize VPS
updates with a shared lock, recreate the Compose stack, wait for it to become
healthy, and check the updated service inside its container.

## Back up

Create regular off-server backups of both PostgreSQL and the `storage_data`
volume. A database dump can be created with:

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > marketplace.sql
```

Do not use `docker compose down --volumes` in production; it deletes the named
data volumes. Test restoration before relying on any backup process.

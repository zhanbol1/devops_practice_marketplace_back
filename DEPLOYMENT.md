# Production deployment on a VPS

This deployment serves the Flutter web application, FastAPI, WebSockets, and
uploaded images from one HTTPS domain. PostgreSQL and SeaweedFS are reachable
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

Set the public hostname in `DOMAIN` and point its DNS record to the VPS. Database connection URLs are constructed by
the application, so `POSTGRES_PASSWORD` may contain arbitrary generated
characters. Never commit `.env`.

Caddy automatically obtains and renews a publicly trusted TLS certificate for
the configured domain. `ACME_EMAIL` is used for certificate account notices.

## Deploy

### Existing installations and data migrations

Back up PostgreSQL and `storage_data` before upgrading an older installation.
The migration history includes these irreversible data changes:

- `k9f0a1b2c3d4` truncates profiles and related application data and deletes every
  object in the configured S3 bucket when introducing passwordless sign-in.
- `l0a1b2c3d4e5` deletes accounts outside `@ucentralasia.org`, except the reserved
  admin, and their related database records.
- `m1b2c3d4e5f6` clears the reserved admin's password hash. The next password
  submitted to `/api/v1/auth/email/verify` for that account becomes its password.

These run once when upgrading past each revision. Review the pending revisions
before starting Compose, which applies migrations automatically. Initialize the
reserved admin password before exposing a new or reset installation publicly.

### Start the stack

```bash
docker compose config --quiet
docker compose build --pull
docker compose up -d
docker compose ps
docker compose logs --tail=100 migrate web caddy
```

The one-shot `migrate` container applies Alembic migrations before the API is
allowed to start. Open `https://DOMAIN` after Caddy obtains the certificate.

Verify the public service:

```bash
curl --fail --show-error https://DOMAIN/health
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

The backend workflow runs `migrate` and updates `web` and `caddy`, while the frontend
workflow updates only `frontend`. The workflows serialize VPS updates with a
shared lock, leave unrelated services untouched, wait for the updated service
to become healthy, and check it inside its container.

## Back up

Create regular off-server backups of both PostgreSQL and the `storage_data`
volume. A database dump can be created with:

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > marketplace.sql
```

Do not use `docker compose down --volumes` in production; it deletes the named
data volumes. Test restoration before relying on any backup process.

## Purge listings archived by older releases

After deploying the permanent-deletion release, run this once to delete image
objects and database records for listings that were previously archived:

```bash
docker compose exec web python -m app.maintenance.purge_archived_items
```

The command only removes image objects belonging to the configured
`S3_PUBLIC_URL` and `S3_BUCKET`. It then permanently deletes the archived item
rows and their related favorites. Chats and messages are preserved; messages
that referenced the removed photos show a deleted-image marker.

## Preserve chats after listing deletion

Migration `n2c3d4e5f6a7` changes the listing reference in chat rooms to nullable
with `ON DELETE SET NULL`, and adds `messages.image_deleted`. Apply it before
running the updated API (the Compose migration service does this automatically).
Deploy the updated Flutter client as well: chat responses can now contain null
`item_id` and `item`, and message responses include `image_deleted`.

Deleting a listing still removes the listing, its managed photos, and favorites.
Existing chat participants retain their messages and can continue chatting.
Photos from that listing are labeled `Deleted image`, including photos in a
thread since reused for another listing. Previously deleted chats cannot be
recovered by this migration. Downgrading is refused while chats with null
listing references exist, to avoid discarding those conversations.

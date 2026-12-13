# Deployment

The backend is a stateless Flask API plus PostgreSQL, an upload volume and an
optional Redis instance for shared rate limiting. Local model inference runs on
the client and is never part of this deployment.

## Container stack

```bash
cp backend/.env.example .env   # optional local overrides; compose reads the shell env
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
export SECRET_KEY="$(openssl rand -hex 32)"
export JWT_SECRET_KEY="$(openssl rand -hex 32)"
docker compose up --build
```

The API container runs `flask db upgrade` before Gunicorn. The catalog directory
is mounted read-only from `backend/model-catalog/`; edits apply on the next
request because the file is re-read each time.

Do not publish PostgreSQL or Redis. Only the API port should be exposed, and it
should normally sit behind an HTTPS reverse proxy.

## Required production settings

| Setting | Requirement |
| --- | --- |
| `FLASK_ENV` | `production`; refuses weak secrets and `DEBUG=true` |
| `SECRET_KEY` | ≥ 32 random characters, not the development default |
| `JWT_SECRET_KEY` | Separate ≥ 32-character secret |
| `DATABASE_URL` | PostgreSQL (`postgresql+psycopg://...`) |
| `CORS_ORIGINS` | Exact frontend origins; never `*` |
| `RATELIMIT_STORAGE_URI` | Shared Redis in multi-process deployments |
| `UPLOAD_DIR` | Persistent volume; do not bake uploads into the image |

`MODEL_CATALOG_PATH` must point at the reviewed catalog file. Leaving the
default empty catalog is safer than publishing unverified entries.

## Reverse proxy and TLS

Terminate HTTPS at the proxy and forward `X-Forwarded-For` and
`X-Forwarded-Proto`. Restrict CORS to the real frontend origin. Keep upload and
request body limits aligned with `MAX_CONTENT_LENGTH`. Rate limits apply per
client address; proxies must set trustworthy forwarding headers
(`FORWARDED_ALLOW_IPS`).

## Migrations

```bash
flask --app wsgi db upgrade
```

Run migrations once per release before starting new workers. Use a lock or a
one-off job so parallel instances do not race. Back up the database first; see
[`MIGRATIONS.md`](MIGRATIONS.md).

## Persistence and backups

- PostgreSQL stores accounts, Spaces, memberships, assignments, notifications,
  change log and sync receipts.
- The uploads volume stores resource bytes; back it up with the database or
  document resources as lost.
- The model catalog is configuration, not user data; keep it in version control
  and deploy it read-only.
- Redis holds rate-limit counters only and can be flushed.

## Scaling notes

- The app is stateless: JWT sessions, database-backed refresh sessions and sync
  receipts require no sticky sessions.
- Use multiple Gunicorn workers with Redis-backed rate limiting.
- SQLite is for development and tests only; it serializes writes and is not a
  production database.
- Long-running background work (future Celery jobs) should be a separate
  service. The current API does not require a worker for local inference.
- The sync change feed and upload streaming are database/disk bound; monitor
  latency, connection pool usage and free disk space.

## Health and operations

- Liveness: `GET /healthz`
- Readiness (database): `GET /api/v1/health/ready`
- Service version: `GET /api/v1/health`
- Logs are line-oriented key/value records; secrets and operation payloads are
  not logged. Collect stdout with your platform's log driver.

## Key rotation

Rotating `JWT_SECRET_KEY` invalidates existing access and refresh tokens, which
is the safe emergency response. Users must sign in again. Rotating `SECRET_KEY`
also invalidates signed sync cursors; clients recover by pulling from an empty
cursor. Planned rotation should be scheduled with downtime or forced re-login.

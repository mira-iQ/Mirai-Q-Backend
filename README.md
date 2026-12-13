# Mirai-Q Backend

Offline-first REST API for the Mirai-Q learning platform. The Flask service is
authoritative for shared cloud state — accounts, Spaces, memberships, resources,
assignments, study sessions, notifications, shared AI output and sync — while
private chats, local documents, embeddings and model weights stay on the device.

Model weights are never downloaded or proxied by this service. The catalog
endpoint only returns operator-approved GGUF metadata and a pinned download URL.

## Layout

```text
backend/            Flask application, tests, migrations, catalog
  app/              config, extensions, models, policies, repositories,
                    services, schemas, API blueprints, sync engine
  migrations/       Alembic revisions (Flask-Migrate)
  model-catalog/    curated, fail-closed GGUF catalog (empty by default)
  tests/            pytest suite with in-memory SQLite
docs/               API, authorization, migrations and sync guides
miraiq_backend_blueprint_5_md_files/
                    original product and security design documents
```

## Quick start

```bash
cd backend
python -m venv ../.venv
source ../.venv/bin/activate
pip install -r requirements/dev.txt
cp .env.example .env            # set real secrets before deploying
flask --app wsgi db upgrade     # apply migrations
flask --app wsgi run
```

For a throwaway development database, `flask --app wsgi init-db` creates all
tables directly. Open `http://127.0.0.1:5000/api/v1/health`.

Run the tests from `backend/`:

```bash
pytest
```

The test suite uses a fresh in-memory SQLite database per test and does not
need network access or a downloaded model.

## Configuration

Configuration is read from environment variables (see `backend/.env.example`).
Important values:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` / `JWT_SECRET_KEY` | Session and signing secrets; must be long and distinct |
| `DATABASE_URL` | SQLite for local dev; PostgreSQL in production |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | Token lifetimes; refresh tokens rotate |
| `CORS_ORIGINS` | Exact allowed origins, comma separated |
| `UPLOAD_DIR`, `RESOURCE_MAX_BYTES`, `MAX_CONTENT_LENGTH` | Resource storage and upload bounds |
| `SYNC_MAX_BATCH_OPERATIONS`, `SYNC_MAX_PAYLOAD_BYTES` | Offline batch bounds |
| `INVITE_TOKEN_TTL_SECONDS` | Space invite lifetime |
| `MODEL_CATALOG_PATH` | Curated catalog file; empty by default |
| `GOOGLE_CLIENT_ID` / `GOOGLE_ISSUER` | Optional Google OIDC verification |
| `REDIS_URL` / `CELERY_*` | Optional background work, never required for local inference |

Production refuses to start with the development secret keys.

## API

All routes are under `/api/v1` except `GET /healthz`. See
[`docs/API.md`](docs/API.md) for the full route reference, error envelope and
pagination conventions.

Highlights:

- JWT access tokens plus single-use, rotating refresh tokens with reuse
  detection and session revocation.
- Space roles `owner`, `admin`, `member` enforced by centralized policies.
- Private Spaces return `404` to non-members; discovery only returns public,
  live, unarchived Spaces.
- Invites store only a hash; join requests accept atomically exactly once.
- Resource uploads are streamed, size-checked, type-allowlisted and stored
  under server-generated keys.
- Assignment submissions are append-only.
- `POST /sync/batch` applies bounded operations independently with idempotency
  receipts and version conflicts; `GET /sync/changes` returns a signed,
  user-scoped cursor feed with tombstones.

## Security posture

- Passwords are hashed with Argon2id.
- Client-supplied roles, owner ids and user ids are never trusted.
- Logs redact secrets and avoid operation payloads.
- Private content is never included in public discovery or change feeds.
- The default model catalog is empty; add only verified entries after checking
  provenance, license, revision and SHA-256. Do not ship placeholders.

See [`docs/AUTHORIZATION.md`](docs/AUTHORIZATION.md),
[`docs/OFFLINE_SYNC.md`](docs/OFFLINE_SYNC.md) and
[`docs/MIGRATIONS.md`](docs/MIGRATIONS.md) for details.

## License

Proprietary. All rights reserved.

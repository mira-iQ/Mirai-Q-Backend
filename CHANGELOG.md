# Changelog

All notable changes to the Mirai-Q backend. This project follows semantic
versioning once client compatibility is frozen.

## [0.1.0] - 2026-12-13

### Added

- Flask application factory with development/testing/production configuration
  and production secret validation.
- SQLAlchemy models for users, refresh sessions, Spaces, memberships, join
  requests, resources, assignments, submissions, study sessions, shared agent
  runs, notifications, preferences and the sync journal, plus the initial
  Alembic migration.
- Email/password registration and login with Argon2id, rotating single-use
  refresh tokens, reuse detection, logout, session listing/revocation and
  optional Google OIDC verification.
- Profile read/update/deletion request, password change and session management.
- Centralized object-level policies and role checks for Space roles, resources,
  assignments, study sessions, shared runs, notifications and sync.
- Space lifecycle, public discovery, hashed invite tokens, join-by-invite and
  atomic join request review with notifications.
- Membership management, leaving and ownership transfer.
- Streamed, size-bounded resource uploads with extension allowlisting,
  checksummed storage and authorized downloads.
- Assignments with append-only submissions and member/manager visibility.
- Study sessions with time validation and edit rules.
- Explicit sharing of local AI outputs with idempotent client run ids.
- Offline sync: bounded batches, per-operation receipts, replay-safe
  idempotency, version conflicts, tombstoned change feed, signed user-bound
  cursors and change journaling for REST mutations.
- In-app notifications with categories, preferences and join request hooks.
- Fail-closed GGUF model catalog endpoint with pinned revisions, SHA-256,
  HTTPS-only URLs and an empty default catalog.
- Documentation for the API, authorization, migrations, offline sync, model
  catalog and deployment.
- Docker image, Compose stack with PostgreSQL and Redis, Gunicorn config,
  Makefile targets and GitHub Actions test workflow.
- 68 pytest tests covering auth, policies, Spaces, collaboration, shared runs,
  sync, notifications and the model catalog.

### Security

- Private Spaces return 404 to non-members; discovery is limited to public,
  live, unarchived Spaces.
- Client-supplied roles, owners and user ids are never trusted.
- Invite tokens and refresh tokens are stored hashed.
- Uploads are streamed, bounded and type-restricted.
- Sync permissions and membership are re-checked at apply time; cursors are
  signed and user-bound.
- Logs avoid secrets and operation payloads.

### Not included yet

- Model weights are never downloaded or hosted by the backend.
- No automatic upload of private chats, local documents, embeddings or prompts.
- No Celery workers or other background job infrastructure.
- No WebSocket transport; clients use the signed change feed for catch-up.

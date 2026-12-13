# HTTP API reference

All JSON routes live under `/api/v1` unless stated otherwise. Authenticated
routes require `Authorization: Bearer <access_token>`.

## Errors

Errors use a consistent envelope:

```json
{"error": {"code": "forbidden", "message": "You do not have permission", "details": {}}}
```

| Status | Meaning |
| --- | --- |
| 400 | Malformed request or invalid sync cursor |
| 401 | Missing/expired authentication |
| 403 | Authenticated but not allowed |
| 404 | Missing resource, or private Space hidden from a non-member |
| 409 | Conflict (duplicate, stale state, membership rules) |
| 413 | Upload or batch too large |
| 415 | Unsupported upload type |
| 422 | Schema validation failed |
| 429 | Rate limit exceeded |

## Pagination

List endpoints accept `page` and `per_page` (bounded). Responses include:

```json
{"items": [], "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0,
 "has_next": false, "has_prev": false}}
```

The collection key is named per route (`spaces`, `resources`, `assignments`,
`study_sessions`, `shared_agent_runs`, `notifications`, `requests`).

## Health

| Method | Route | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/healthz` | no | Root liveness probe |
| GET | `/api/v1/health` | no | Service and version |
| GET | `/api/v1/health/ready` | no | Database readiness |

## Authentication and profile

| Method | Route | Purpose |
| --- | --- | --- |
| POST | `/auth/register` | Create an email/password account |
| POST | `/auth/login` | Issue an access/refresh token pair |
| POST | `/auth/refresh` | Rotate a single-use refresh token |
| POST | `/auth/logout` | Revoke the current device session |
| POST | `/auth/google` | Verify a Google ID token |
| GET/PATCH/DELETE | `/me` | Read, update or request deletion of the profile |
| POST | `/me/password` | Change password and revoke other sessions |
| GET | `/me/sessions` | List active refresh sessions |
| DELETE | `/me/sessions/{jti}` | Revoke one session |

Refresh tokens are stored hashed by `jti`; reuse revokes all sessions.

## Spaces

| Method | Route | Purpose |
| --- | --- | --- |
| GET/POST | `/spaces` | List my Spaces / create a Space |
| GET | `/spaces/discover?q=&page=&per_page=` | Discover public Spaces |
| GET/PATCH/DELETE | `/spaces/{space_id}` | Read, update or soft-delete |
| POST | `/spaces/{space_id}/archive` | Archive (managers) |
| POST | `/spaces/join-by-invite` | Join with `{"token": "..."}` |
| POST/DELETE | `/spaces/{space_id}/invite` | Rotate or revoke the invite token |

The raw invite token is returned once; only its hash is stored. Private Spaces
return `404` to outsiders. Only the owner may delete or transfer a Space.

## Join requests

| Method | Route | Purpose |
| --- | --- | --- |
| POST | `/spaces/{space_id}/join-requests` | Request to join a public Space |
| GET | `/join-requests/incoming` | Pending requests for managed Spaces |
| GET | `/join-requests/mine` | My requests |
| POST | `/join-requests/{request_id}/decision` | `{"decision": "accept"}` or `reject` |
| DELETE | `/join-requests/{request_id}` | Cancel my pending request |

Acceptance and membership creation are atomic and idempotent.

## Memberships

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/spaces/{space_id}/members` | List active members |
| PATCH | `/spaces/{space_id}/members/{membership_id}` | Promote/demote (`admin`/`member`) |
| DELETE | `/spaces/{space_id}/members/{membership_id}` | Remove a member |
| POST | `/spaces/{space_id}/leave` | Leave (owner must transfer first) |
| POST | `/spaces/{space_id}/transfer` | `{"new_owner_id": "..."}` |

Admins cannot modify other admins or the owner. Ownership changes only through
transfer.

## Resources

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/spaces/{space_id}/resources` | List resource metadata |
| POST | `/spaces/{space_id}/resources` | Multipart upload field `file` |
| GET | `/spaces/{space_id}/resources/{id}/download` | Authorized download |
| DELETE | `/spaces/{space_id}/resources/{id}` | Soft-delete (uploader or manager) |

Uploads are streamed, size-bounded (`RESOURCE_MAX_BYTES`), restricted to an
allowlist of document/media extensions, stored under generated keys, and served
as attachments with `X-Content-Type-Options: nosniff`.

## Assignments and submissions

| Method | Route | Purpose |
| --- | --- | --- |
| GET/POST | `/spaces/{space_id}/assignments` | List/create assignments |
| GET/PATCH/DELETE | `/assignments/{assignment_id}` | Read/update/delete |
| GET | `/assignments/{assignment_id}/submissions` | Managers/creator see all; members see own |
| POST | `/assignments/{assignment_id}/submissions` | Append a submission |

Submissions are append-only; existing answers are never overwritten.

## Study sessions

| Method | Route | Purpose |
| --- | --- | --- |
| GET/POST | `/spaces/{space_id}/study-sessions` | List/create sessions |
| GET/PATCH/DELETE | `/study-sessions/{session_id}` | Read/update/delete |

`ends_at` must be after `starts_at`. Managers and the creator may edit.

## Shared agent runs

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/spaces/{space_id}/shared-agent-runs` | List published runs |
| POST | `/spaces/{space_id}/shared-agent-runs` | Explicitly publish a local result |

`client_run_id` is idempotent per Space. Private prompts are never uploaded; a
run exists only after an explicit share.

## Notifications

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/notifications?unread=true&category=` | List my notifications |
| PATCH | `/notifications/{notification_id}` | Mark read (idempotent) |
| GET/PATCH | `/notifications/preferences` | Read/update per-category preferences |

Preferences gate in-app delivery on the server. Join requests and decisions
create notifications for the relevant users.

## Model catalog

| Method | Route | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/models/catalog?q=&format=gguf` | no | Approved model metadata |

Only entries marked `approved` with an immutable commit revision, 64-hex SHA-256,
safe `.gguf` filename and HTTPS URLs are returned. The default catalog is empty.
Model binaries are downloaded directly from Hugging Face by the client.

## Offline sync

| Method | Route | Purpose |
| --- | --- | --- |
| POST | `/sync/batch` | Apply bounded queued operations |
| GET | `/sync/changes?cursor=&limit=` | Pull changes after an opaque cursor |

Example batch operation:

```json
{
  "device_id": "device-uuid",
  "operations": [
    {
      "operation_id": "globally-unique-id",
      "type": "assignment.update",
      "entity_id": "uuid",
      "base_version": 3,
      "payload": {"title": "Revision notes"}
    }
  ]
}
```

Supported operations: `assignment.create`, `assignment.update`,
`assignment.delete`, `assignment.submit`, `study_session.create`,
`study_session.update`, `study_session.delete`, `notification.read`.

Each operation gets its own result (`applied`, `conflict`, `rejected`) and an
idempotency receipt. Duplicate `operation_id` values replay the original result
with `"duplicate": true`. Stale `base_version` returns `409`-style conflict data
including the current server entity. Membership and role are re-checked at sync
time, so queued writes from removed members are rejected.

`GET /sync/changes` returns entries for the user record and for Spaces the user
currently belongs to, ordered by an increasing sequence. Deletions are
tombstones. The `next_cursor` is signed and bound to the authenticated user;
passing another user's or a tampered cursor returns `400`.

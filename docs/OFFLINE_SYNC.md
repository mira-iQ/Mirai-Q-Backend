# Offline synchronization

The Flask backend is authoritative for shared cloud state. Local inference,
private conversations, local documents and embeddings never depend on it and
are never uploaded automatically.

## What is synced

| Data | Owner | Sync behaviour |
| --- | --- | --- |
| Model weights | device | Never uploaded; downloaded from the approved catalog |
| Private prompts/chats | device | Never uploaded unless the user explicitly shares a run |
| Local documents/embeddings | device | Never uploaded by default |
| Profile | server | Pull/push permitted fields |
| Spaces and memberships | server | Server authoritative |
| Resources | server + object storage | Metadata synced; bytes uploaded/downloaded explicitly |
| Assignments and submissions | server | Queued edits; submissions append-only |
| Study sessions | server | Queued edits with version checks |
| Notifications | server | Created server-side; read state monotonic |
| Shared AI output | server | Only after explicit publication |

## Operation format

```json
{
  "operation_id": "globally-unique-id",
  "type": "assignment.update",
  "entity_id": "uuid",
  "base_version": 3,
  "payload": {"title": "Revision notes"}
}
```

`POST /api/v1/sync/batch` accepts `device_id` plus a bounded list of operations.
The server applies each operation independently and returns an individual
result, so one invalid operation does not block the rest of the batch.

```json
{
  "results": [
    {
      "operation_id": "globally-unique-id",
      "status": "applied",
      "server_version": 4,
      "entity": {"id": "uuid", "title": "Revision notes"}
    }
  ],
  "server_cursor": "opaque-signed-cursor"
}
```

Statuses:

- `applied` — committed; `server_version` and canonical entity included.
- `conflict` — the client sent a stale `base_version`; the current server
  entity is returned so the client can merge or let the user decide.
- `rejected` — not allowed, invalid payload, unsupported type, or the Space or
  record no longer exists.

## Supported operations

| Type | Entity | Payload | Version |
| --- | --- | --- | --- |
| `assignment.create` | client UUID | `space_id`, `title`, optional `instructions`, `due_at` | not required |
| `assignment.update` | assignment UUID | any of `title`, `instructions`, `due_at` | required |
| `assignment.delete` | assignment UUID | empty | required |
| `assignment.submit` | client UUID | `assignment_id`, `answer` | not required |
| `study_session.create` | client UUID | `space_id`, `title`, `starts_at`, optional `ends_at` | not required |
| `study_session.update` | session UUID | any of `title`, `starts_at`, `ends_at` | required |
| `study_session.delete` | session UUID | empty | required |
| `notification.read` | notification UUID | empty | not required |

Permissions are re-evaluated at sync time using the verified session. If a
member was removed while offline, queued writes to that Space are rejected with
`forbidden`.

## Idempotency

Every `operation_id` is unique. The server stores the original result in a sync
receipt. Retrying the same operation returns the stored result with
`"duplicate": true` instead of applying it again — safe for outbox retries after
timeouts or app restarts.

The receipt is committed in the same transaction as the mutation and its change
log entry.

## Conflicts

| Data | Policy |
| --- | --- |
| Assignment fields | Version conflict; return server entity |
| Assignment submission | Append-only; never overwrite |
| Study session | Version conflict; return server entity |
| Membership/roles | Server authoritative; no client merge |
| Join request state | Server state machine; no client merge |
| Shared AI output | Append-only publication |
| Notification read state | Monotonic: `read` wins |

On `conflict`, the response includes `server_version`, the canonical `entity`
and an `error.code` of `version_conflict`. The client should re-fetch or merge.

## Pulling changes

```http
GET /api/v1/sync/changes?cursor=<opaque>&limit=200
```

Response:

```json
{
  "changes": [
    {
      "seq": 41,
      "scope": "space",
      "space_id": "uuid",
      "entity_type": "assignment",
      "entity_id": "uuid",
      "operation": "update",
      "version": 4,
      "payload": {"id": "uuid", "title": "Revision notes"},
      "created_at": "2026-12-12T04:00:00Z"
    }
  ],
  "has_more": false,
  "next_cursor": "opaque-signed-cursor"
}
```

- Cursors are opaque, signed with the server secret and bound to the
  authenticated user. Tampered or other users' cursors return `400`.
- Entries are returned in increasing `seq` order. Keep pulling with
  `next_cursor` while `has_more` is true.
- Feeds are scoped to the user record and to Spaces the user is currently an
  active member of.
- Deletions appear as tombstones with `"operation": "delete"` so clients can
  remove cached records.
- Changes are journaled for REST mutations as well as sync operations: Spaces,
  memberships, resources, assignments, submissions, study sessions, shared runs,
  profiles and notification read state.
- Memberships and join requests remain server-authoritative; clients should
  invalidate caches when a Space is no longer accessible.

## Client guidance

1. Write local entities and outbox operations in one IndexedDB transaction.
2. Give every operation a stable UUID idempotency key.
3. Retry with exponential backoff; never delete an outbox entry before an ACK.
4. Persist the last successful `next_cursor`; replaying an old cursor is safe
   and returns the same ordering.
5. Surface pending, syncing, synced, conflict and failed states to the user.
6. Revalidate membership on the server at sync time; do not publish queued
   writes if the Space is no longer accessible locally.
7. Pull changes on reconnect to recover from missed realtime events.

## Limits

Configured by `SYNC_MAX_BATCH_OPERATIONS` (default 100) and
`SYNC_MAX_PAYLOAD_BYTES` (default 256 KiB per batch, measured across payloads).
Oversized batches return `422`. The batch endpoint is rate limited; retries
should use backoff and jitter.

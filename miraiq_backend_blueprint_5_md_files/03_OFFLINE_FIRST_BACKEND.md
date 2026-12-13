# Mirai-Q — Offline-First Backend and Synchronization Design

## 1. Core principle

The app must not confuse **offline-capable** with **cloud-dependent but cached**.

A learner must be able to:
- open the installed app shell;
- access an already downloaded local model;
- ask questions against locally indexed resources;
- read saved conversations and downloaded learning resources;
- create personal study notes and local reminders;
- queue selected Space actions for later synchronization.

The Flask backend is authoritative for shared cloud state, but it is not in the critical path for private local inference.

## 2. Data ownership matrix

| Data | Local device | Flask/PostgreSQL | Sync default |
|---|---|---|---|
| Model binary | Yes, app-private | No | Never upload |
| Private prompt history | Yes | No | Never, unless user opts in to backup |
| Personal local documents | Yes | No | Never by default |
| Local embeddings/index | Yes | No | Never by default |
| User profile | Cached subset | Yes | Pull/push permitted fields |
| Space membership | Cached | Yes | Server authoritative |
| Space resources | Cached copies/metadata | Yes + object storage | Explicit upload/download |
| Shared AI output | Cached | Yes | Only after explicit share |
| Assignments/sessions | Cached | Yes | Queue offline edits |
| Notifications | Cached | Yes | Server + local scheduled |
| Sync operation queue | Yes | Idempotency receipts | On connectivity |

Do not silently upload a private chat, a model file, local documents or embeddings.

## 3. Frontend persistence layers

### Service worker
Use Workbox or a carefully maintained service worker to cache:
- app shell HTML/CSS/JS;
- icons and fonts;
- versioned static assets;
- selected non-sensitive public metadata if appropriate.

Do not cache authenticated API responses indiscriminately. Do not cache model binaries in the service worker Cache API as the primary model store. Use native app-private file storage for large model files and IndexedDB for metadata/queues.

### IndexedDB
Use IndexedDB for:
- local conversations and messages;
- local Space cache;
- assignments and schedules;
- pending operations;
- notification preferences;
- model catalog metadata;
- prompt history (last ten prompts);
- document and index metadata.

For larger files, use the native filesystem bridge. Browser storage quotas and eviction policies vary; treat browser-only storage as best-effort and provide export/backup options.

### Suggested stores

```text
users
spaces
memberships
space_messages
resources_metadata
assignments
study_sessions
notifications
local_conversations
local_messages
local_documents
local_chunks
local_embeddings
installed_models
prompt_history
outbox
sync_cursors
```

## 4. Outbox pattern

Every offline-capable mutation becomes a durable outbox operation.

```json
{
  "operation_id": "uuid",
  "entity_type": "assignment",
  "entity_id": "uuid",
  "operation": "update",
  "base_version": 7,
  "client_id": "device-uuid",
  "created_at": "2026-12-12T04:00:00Z",
  "payload": {"title": "Read chapter 4"},
  "state": "pending",
  "retry_count": 0
}
```

Rules:
1. Write the local entity and outbox event in one IndexedDB transaction.
2. Give every operation a globally unique idempotency key.
3. Retry with exponential backoff and jitter.
4. Never delete an outbox event until the server acknowledges it.
5. Server stores processed operation IDs and returns the original result for duplicate retries.
6. Use per-entity versions or ETags to detect stale updates.
7. Expose sync state to users: pending, syncing, synced, conflict, failed.

## 5. Synchronization sequence

```mermaid
sequenceDiagram
    actor Learner
    participant UI as React PWA
    participant IDB as IndexedDB
    participant Outbox as Sync worker
    participant API as Flask API
    participant DB as PostgreSQL

    Learner->>UI: Edit an assignment offline
    UI->>IDB: Save local assignment + outbox event atomically
    UI-->>Learner: Saved on this device
    Note over UI,API: Network returns
    Outbox->>IDB: Read pending operations
    Outbox->>API: POST /sync/batch (idempotency keys)
    API->>DB: Validate permissions + apply transaction
    DB-->>API: Applied operation IDs + server versions
    API-->>Outbox: ACK + canonical records
    Outbox->>IDB: Mark acknowledged, update version
    Outbox->>API: GET /sync/changes?cursor=...
    API->>DB: Read changes after cursor
    DB-->>API: Changed records
    API-->>Outbox: Changes + next cursor
    Outbox->>IDB: Merge local cache
```

## 6. Flask sync API

### `POST /api/v1/sync/batch`

Accept a bounded batch of operations. Validate each operation independently or reject the whole batch according to a documented transaction policy. For the MVP, use a per-operation result so one invalid operation does not block unrelated operations.

Example request:

```json
{
  "device_id": "device-uuid",
  "operations": [
    {
      "operation_id": "uuid",
      "type": "assignment.update",
      "entity_id": "uuid",
      "base_version": 3,
      "payload": {"title": "Revision notes"}
    }
  ]
}
```

Example response:

```json
{
  "results": [
    {
      "operation_id": "uuid",
      "status": "applied",
      "server_version": 4,
      "entity": {"id": "uuid", "title": "Revision notes"}
    }
  ],
  "server_cursor": "opaque-cursor"
}
```

### `GET /api/v1/sync/changes?cursor=...`

Return only records the authenticated user is authorized to see. Use an opaque cursor, not a client-controlled timestamp alone. Include deletions as tombstones so offline clients can remove deleted records. Cursor must be scoped to user/device and safe to replay.

## 7. Conflict resolution

Do not apply “last write wins” to every object. Choose policy by data type:

| Data | Conflict policy |
|---|---|
| Personal note | Version conflict; optionally offer keep local/remote |
| Assignment title/description | Version conflict or field-level merge |
| Assignment submission | Append-only; never overwrite silently |
| Study session | Version conflict; notify affected members |
| Membership/roles | Server authoritative; never client-merge |
| Join request | Server state machine; server authoritative |
| Shared AI output | Append-only; immutable after publication or versioned edit |
| Notification read state | Monotonic merge (`read` wins) |

If a user loses membership while offline, queued writes to that Space must be rejected on sync. The client should retain a local copy for export but must not publish it.

## 8. Offline behavior for each Mirai-Q module

### Personal agent
- Always local when the selected model and required local index are installed.
- Store private conversation locally.
- Keep last ten prompts locally for Settings.
- If no compatible model is installed, show download/import instructions; do not pretend offline AI is available.

### Spaces
- Show last-synced Space data with an “as of” timestamp.
- Permit drafts and queued posts when the user was previously authorized.
- Revalidate membership and role on the server at sync time.
- Public Space discovery and new join requests need internet; show a clear offline state.

### Assignments and study sessions
- Cache assigned tasks and schedules.
- Allow offline drafts/submissions.
- Queue edits with stable IDs.
- Use local notifications for reminders already stored on the device.
- Server-created reminders and cross-device notifications require connectivity.

### Notifications
- Persist notifications locally after retrieval.
- Mark-read can queue offline.
- Push delivery requires network and OS permission.
- Do not claim a server event arrived while offline.

## 9. Realtime and background work

Use WebSockets (e.g., Flask-SocketIO) or Server-Sent Events for online Space updates. Realtime is an enhancement, not the only delivery mechanism. On reconnect, run sync to recover missed events.

Use Celery/RQ with Redis for:
- email delivery;
- scheduled reminders;
- document processing for cloud-shared resources;
- thumbnail generation;
- notification fan-out.

Do not make the offline local RAG agent depend on Celery.

## 10. Security rules for synchronization

- Authenticate every sync request.
- Authorize every operation against current server-side membership/role.
- Validate entity ownership and allowed fields.
- Enforce payload size, operation count and rate limits.
- Use idempotency keys and unique constraints.
- Reject unknown operation types.
- Never trust client-supplied `user_id`, `role`, `owner_id` or `is_admin`.
- Do not accept local file paths or arbitrary filesystem paths from clients.
- Treat sync payload text as untrusted content.
- Audit membership changes and sensitive actions.
- Ensure private personal agent data is excluded from sync by default.

## 11. PWA and native storage caveats

A PWA service worker can cache the application shell, but it does not grant unrestricted access to device storage or background execution. Browser storage may be evicted. For large GGUF files and OS share-to-app support, use a native Capacitor bridge and store the file in app-private storage. Keep a browser-only fallback with explicit limitations.

## 12. Acceptance tests

- App shell opens in airplane mode after first install.
- Downloaded model loads in airplane mode.
- Private prompt does not create a network request.
- Offline assignment edit survives app force-close.
- Repeated sync request does not create duplicate records.
- Revoked Space member cannot publish queued changes.
- Conflict is visible and recoverable.
- Model file is never added to sync queue.
- User can export personal notes/conversations before account deletion.
- Reconnect recovers missed Space events using cursor sync.

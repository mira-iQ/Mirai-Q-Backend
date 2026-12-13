# Mirai-Q Backend & Product Architecture

> Implementation blueprint for a Flask backend, React PWA client, and private on-device RAG assistant.
> Target: offline-first learning support for individual learners and collaborative study Spaces.

## 1. Product definition

Mirai-Q has two connected operating modes:

1. **Personal learning:** a learner chats privately with a local RAG agent, imports learning materials, asks questions, creates study plans and receives explanations. Private conversations must never appear in a Space unless the learner explicitly shares a result.
2. **Collaborative Spaces:** a user creates a public or private study group. Members collaborate, share resources, plan study sessions, work on assignments and optionally share AI-generated outputs. A shared AI output is visible to authorized Space members.

The downloaded model and local RAG index must continue working without an internet connection. The cloud backend coordinates identity, discovery, membership, shared resources, cross-device sync and optional cloud services. It must not be required for local inference.

## 2. Architecture decision — important

Use **Flask for the cloud API** and a **native mobile inference bridge** for the local model.

The requirement to import and share arbitrary `.gguf` files points naturally to **llama.cpp**, because GGUF is its model format and it has Android/iOS integration paths. MLC LLM is also a strong mobile/WebGPU runtime, but its normal deployment workflow uses MLC-converted model artifacts and compiled model libraries. Do not assume an arbitrary GGUF can be loaded directly by MLC LLM.

Recommended decision:
- **MVP that accepts GGUF files:** llama.cpp through Android JNI/Kotlin and iOS Swift/Objective-C++.
- **Optional future MLC build:** publish a separate, platform-specific MLC model package for devices where its compiled runtime gives better performance.
- Keep a shared TypeScript `LocalAgent` interface so the UI does not depend on a particular runtime.

A plain browser PWA cannot reliably receive Android share intents, scan arbitrary folders, or keep large model files in a durable native app directory on every mobile browser. Package the React PWA inside **Capacitor** (or build equivalent native shells) when you need native file sharing, persistent file access and native inference. The same React UI can still run as a web PWA with reduced capabilities.

## 3. System architecture

```mermaid
flowchart TB
    U[Student] --> UI[React PWA UI]
    UI --> SW[Service Worker]
    UI --> IDB[IndexedDB: local data + sync queue]
    UI --> BRIDGE[Capacitor Native Bridge]
    BRIDGE --> FS[App-private Model Store]
    BRIDGE --> RT[llama.cpp Runtime]
    RT --> RAG[Local RAG Pipeline]
    RAG --> DOCS[Local documents + vector index]
    RAG --> PROMPT[Prompt composer + policy]
    PROMPT --> LLM[Downloaded GGUF model]

    UI --> API[Flask REST API]
    API --> AUTH[Auth + Authorization]
    API --> DB[(PostgreSQL)]
    API --> OBJ[Object storage]
    API --> JOBS[Redis / Celery or RQ]
    API --> WS[WebSocket / SSE]
    JOBS --> NOTIFY[Notifications + scheduled reminders]
    WS --> UI
```

### Responsibilities

| Component | Owns | Must not own |
|---|---|---|
| React PWA | screens, user actions, local-first UX | model inference internals |
| Service worker | static asset caching, app shell, update lifecycle | large model inference |
| IndexedDB | local chats, metadata, offline queue, local index metadata | sole storage for multi-GB model files |
| Native bridge | file import/share handling, app-private files, model runtime calls | business authorization |
| llama.cpp | GGUF loading and token generation | user accounts or Space permissions |
| Local RAG | chunking, retrieval, prompt assembly | cloud membership decisions |
| Flask API | identity, Spaces, sync, permissions, cloud records | required path for offline personal inference |
| PostgreSQL | canonical shared records | transient token-by-token generation |
| Redis + worker | background jobs, reminders, indexing | authoritative application data |

## 4. Recommended repository layout

```text
miraiq/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── extensions.py
│   │   ├── api/
│   │   │   ├── v1/__init__.py
│   │   │   ├── auth/routes.py
│   │   │   ├── users/routes.py
│   │   │   ├── spaces/routes.py
│   │   │   ├── memberships/routes.py
│   │   │   ├── join_requests/routes.py
│   │   │   ├── resources/routes.py
│   │   │   ├── assignments/routes.py
│   │   │   ├── schedules/routes.py
│   │   │   ├── agent_catalog/routes.py
│   │   │   ├── sync/routes.py
│   │   │   └── notifications/routes.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── tasks/
│   │   ├── policies/
│   │   └── utils/
│   ├── migrations/
│   ├── tests/
│   ├── wsgi.py
│   ├── requirements/
│   └── Dockerfile
├── mobile/
│   ├── android/              # Kotlin + JNI + llama.cpp
│   ├── ios/                  # Swift + Objective-C++ + llama.cpp
│   └── capacitor.config.ts
├── frontend/
│   ├── public/
│   └── src/
│       ├── app/
│       ├── features/
│       │   ├── auth/
│       │   ├── dashboard/
│       │   ├── spaces/
│       │   ├── requests/
│       │   ├── personal-agent/
│       │   ├── resources/
│       │   ├── assignments/
│       │   ├── schedules/
│       │   ├── notifications/
│       │   └── settings/
│       ├── components/
│       ├── db/
│       ├── offline/
│       ├── agent/
│       └── native/
├── model-catalog/
│   ├── catalog.json
│   └── model-policy.md
├── infra/
│   ├── docker-compose.yml
│   └── nginx/
└── docs/
```

Use Flask application factory, blueprints, SQLAlchemy 2.x, Alembic/Flask-Migrate, Marshmallow or Pydantic for request validation, PostgreSQL, Redis and a worker queue. Keep routes thin: validate input, call a service, serialize the result. Put business logic in services and authorization rules in policy functions.

## 5. Domain model / database schema

```mermaid
erDiagram
    USER ||--o{ SPACE : owns
    USER ||--o{ MEMBERSHIP : joins
    SPACE ||--o{ MEMBERSHIP : has
    USER ||--o{ JOIN_REQUEST : submits
    SPACE ||--o{ JOIN_REQUEST : receives
    SPACE ||--o{ RESOURCE : contains
    USER ||--o{ RESOURCE : uploads
    SPACE ||--o{ ASSIGNMENT : contains
    USER ||--o{ ASSIGNMENT_SUBMISSION : submits
    ASSIGNMENT ||--o{ ASSIGNMENT_SUBMISSION : receives
    SPACE ||--o{ STUDY_SESSION : schedules
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ DEVICE : registers
    USER ||--o{ SYNC_EVENT : creates
    SPACE ||--o{ SHARED_AGENT_RUN : displays
    USER ||--o{ SHARED_AGENT_RUN : shares

    USER {
      uuid id PK
      string username UK
      string email UK
      string password_hash
      string avatar_url
      datetime created_at
      datetime deleted_at
    }
    SPACE {
      uuid id PK
      uuid owner_id FK
      string name
      text description
      boolean is_public
      string invite_code_hash
      datetime created_at
      datetime updated_at
    }
    MEMBERSHIP {
      uuid id PK
      uuid user_id FK
      uuid space_id FK
      string role
      datetime joined_at
      string status
    }
    JOIN_REQUEST {
      uuid id PK
      uuid user_id FK
      uuid space_id FK
      string status
      datetime created_at
      uuid reviewed_by FK
    }
    RESOURCE {
      uuid id PK
      uuid space_id FK
      uuid uploader_id FK
      string filename
      string object_key
      string checksum
      string mime_type
      bigint size_bytes
      datetime created_at
    }
    ASSIGNMENT {
      uuid id PK
      uuid space_id FK
      uuid created_by FK
      string title
      text instructions
      datetime due_at
    }
    ASSIGNMENT_SUBMISSION {
      uuid id PK
      uuid assignment_id FK
      uuid user_id FK
      text answer
      datetime submitted_at
    }
    STUDY_SESSION {
      uuid id PK
      uuid space_id FK
      uuid created_by FK
      string title
      datetime starts_at
      datetime ends_at
    }
    NOTIFICATION {
      uuid id PK
      uuid user_id FK
      string type
      json payload
      datetime read_at
      datetime created_at
    }
    DEVICE {
      uuid id PK
      uuid user_id FK
      string platform
      string push_token
      datetime last_seen_at
    }
    SYNC_EVENT {
      uuid id PK
      uuid user_id FK
      string device_id
      string event_type
      string idempotency_key UK
      json payload
      datetime server_received_at
    }
    SHARED_AGENT_RUN {
      uuid id PK
      uuid space_id FK
      uuid shared_by FK
      string client_run_id
      text prompt
      text output
      json citations
      datetime created_at
    }
```

### Additional local-only entities

These belong on the device, not automatically in the cloud:
- `LocalModel`: model ID, file URI/path, size, SHA-256, quantization, context limit, runtime compatibility, status, last-used timestamp.
- `LocalConversation`: private chat ID, messages, created/updated timestamps, model ID.
- `LocalDocument`: imported file metadata, extraction status, content hash, source URI.
- `LocalChunk`: document ID, chunk text or encrypted local reference, chunk index.
- `LocalEmbedding`: chunk ID, vector, embedding model/version.
- `LocalSyncOperation`: operation UUID, entity type, operation type, payload, created time, retry count and state.
- `PromptHistory`: last ten prompt previews per installed model, stored locally and displayed in Settings.

Do not store raw private prompt history in the cloud by default. A shared run is a separate explicit action and record.

## 6. Core product modules

### Accounts and profile
- Email/password registration and login.
- Google OAuth/OIDC login.
- Username, email, avatar and password change/reset.
- Device/session management.
- Account export and deletion workflow.
- Do not implement “add another account” as multiple users merged into one identity. Support account switching with isolated local profiles and separate auth tokens.

### Spaces
- Create, edit, archive and delete a Space.
- Public Spaces appear in discovery; private Spaces do not appear in search or public API responses.
- Public Space join flow: request → owner/admin review → membership.
- Private Space join flow: valid invite token/code or owner invitation.
- Use role-based permissions: owner, admin, member.
- A member can leave. Owner transfer is required before an owner can leave or delete.
- Space chat/activity feed and shared AI outputs are visible only to current members.

### Dashboard
- Spaces created and joined.
- Recent private chats (local-first).
- Recent Space activity.
- Assignments and due dates.
- Upcoming study sessions.
- Last activity.
- Dashboard API should return cloud data; client merges local-only personal activity.

### Requests
- Discover public Spaces with pagination and search.
- Submit/cancel join requests.
- View requests received for Spaces the user owns/administers.
- Accept/reject with an atomic transaction that creates membership exactly once.

### AI agent
- Personal mode: always private by default.
- Space mode: user explicitly selects a Space and chooses to share the result.
- Local RAG: import documents, extract text, chunk, embed, retrieve and generate.
- Offline mode: local model and local document index required.
- Online mode may optionally use server-side processing, but disclose where data is sent and obtain consent.
- Store citations/source snippets with generated answers so the assistant can show where an answer came from.

### Notifications and settings
- Per-category toggles: Space activity, join requests, AI task completion, assignment reminders, study-session reminders, email and push.
- Respect preferences in the notification service, not only in the frontend.
- Local scheduled notifications should work offline for locally stored events; server reminders require connectivity or push delivery.

## 7. API surface

Prefix: `/api/v1`

| Method | Route | Purpose |
|---|---|---|
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Login |
| POST | `/auth/refresh` | Refresh short-lived access token |
| POST | `/auth/google` | Verify Google ID token / OAuth callback |
| GET/PATCH | `/me` | Read/update profile |
| DELETE | `/me` | Request account deletion |
| GET/POST | `/spaces` | Discover/create Spaces |
| GET/PATCH/DELETE | `/spaces/{space_id}` | Read/update/archive Space |
| POST | `/spaces/{space_id}/join-requests` | Request to join public Space |
| POST | `/spaces/join-by-invite` | Join with invite token |
| GET | `/join-requests/incoming` | Requests for owned/administered Spaces |
| POST | `/join-requests/{request_id}/decision` | Accept/reject |
| GET/POST | `/spaces/{space_id}/resources` | List/upload resources |
| GET/POST | `/spaces/{space_id}/assignments` | List/create assignments |
| POST | `/assignments/{id}/submissions` | Submit work |
| GET/POST | `/spaces/{space_id}/study-sessions` | List/create study sessions |
| GET | `/notifications` | List notifications |
| PATCH | `/notifications/{id}` | Mark read |
| GET | `/models/catalog` | List approved downloadable models |
| POST | `/sync/batch` | Upload queued metadata/events |
| GET | `/sync/changes?cursor=...` | Pull changes since cursor |
| POST | `/spaces/{space_id}/shared-agent-runs` | Explicitly publish a local AI result |

Model binaries should normally be downloaded directly from Hugging Face or a CDN, not proxied through Flask. The catalog API provides trusted repository/file metadata, expected checksum, license, compatibility and size.

## 8. Key interaction sequences

### Public Space request and acceptance

```mermaid
sequenceDiagram
    actor Learner
    participant Web as React PWA
    participant API as Flask API
    participant DB as PostgreSQL
    participant Owner as Space Owner
    Learner->>Web: Search public Spaces
    Web->>API: GET /spaces?visibility=public&q=...
    API->>DB: Query public Spaces only
    DB-->>API: Public results
    API-->>Web: Paginated results
    Learner->>Web: Request to join
    Web->>API: POST /spaces/{id}/join-requests
    API->>DB: Create pending request
    API-->>Web: Request pending
    API->>Owner: Create notification
    Owner->>API: Accept request
    API->>DB: Transaction: accept + create membership
    API-->>Owner: Accepted
    API-->>Learner: Membership notification
```

### Offline personal RAG interaction

```mermaid
sequenceDiagram
    actor Learner
    participant UI as React PWA
    participant Store as Local storage
    participant RAG as Local RAG pipeline
    participant LLM as Native GGUF runtime
    Learner->>UI: Ask a question
    UI->>Store: Load local documents/index + prompt
    UI->>RAG: Retrieve relevant chunks
    RAG->>LLM: System instruction + context + question
    LLM-->>UI: Stream generated tokens
    UI->>Store: Save private conversation locally
    Note over UI,Store: No Flask request is needed for offline personal chat
```

## 9. Engineering standards

- Use UUIDs for public identifiers; never expose sequential database IDs.
- Use database transactions for membership and join-request state changes.
- Use idempotency keys for sync and upload operations.
- Use pagination, filtering and rate limits on list/search endpoints.
- Use UTC timestamps in APIs and render local time in the client.
- Add OpenAPI documentation and integration tests.
- Log security events, but never log passwords, access tokens, full private prompts or document contents.
- Build accessibility, low-bandwidth UX and small-screen layouts into the first release.

## 10. Suggested delivery phases

1. **Foundation:** Flask app factory, PostgreSQL, migrations, auth, profiles, API tests.
2. **Spaces:** visibility, membership, invite links, join requests, permissions.
3. **Learning collaboration:** resources, assignments, study sessions, notifications.
4. **Offline client:** PWA shell, IndexedDB, local queue, import/export, conflict handling.
5. **Local model:** native bridge, GGUF model manager, local RAG, prompt policy.
6. **Sharing and sync:** explicit shared outputs, background retry, realtime events.
7. **Hardening:** threat model, load tests, accessibility, device matrix, privacy review.

## References

- Flask application factories: https://flask.palletsprojects.com/en/stable/patterns/appfactories/
- Flask blueprints: https://flask.palletsprojects.com/en/stable/blueprints/
- llama.cpp Android guide: https://github.com/ggml-org/llama.cpp/blob/master/docs/android.md
- MLC LLM deployment overview: https://llm.mlc.ai/docs/

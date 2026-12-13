# Mirai-Q — Security Requirements and AI Coding-Agent Guardrails

> This file is a binding engineering checklist for any AI coding agent or developer working on Mirai-Q. Security requirements take priority over speed, convenience and feature completeness.

## 1. Mission and non-negotiable rules

Build a privacy-preserving, offline-first learning platform. The local RAG assistant must work without internet after the model and relevant learning materials are installed.

The coding agent MUST:
- preserve the separation between private personal agent data and Space-shared data;
- implement authorization on the Flask server for every protected resource;
- treat all client input, files, model files, retrieved text and sync payloads as untrusted;
- use native OS file-provider APIs rather than broad filesystem access;
- validate downloads and imported GGUF files before use;
- write tests for security-sensitive behavior;
- document any security trade-off before implementing it.

The coding agent MUST NOT:
- upload private prompts, local documents, embeddings or model binaries by default;
- make private Spaces discoverable;
- trust a role, owner ID, user ID or permission flag supplied by the frontend;
- execute code or scripts from a model file;
- hardcode secrets, API keys, OAuth secrets or signing keys in the frontend or mobile bundle;
- disable TLS verification;
- log passwords, bearer tokens, full private prompts or document contents;
- use arbitrary user-supplied URLs as trusted model download sources;
- claim an action succeeded before the server/native runtime confirms it.

## 2. Threat model

Protect against:
- account takeover and credential stuffing;
- insecure direct object reference (IDOR) across users and Spaces;
- unauthorized access to private Space metadata, files, join requests or shared AI outputs;
- malicious prompt injection in imported documents;
- malformed or oversized PDF/document/model files;
- corrupted or substituted model downloads;
- replayed or duplicated offline sync operations;
- leaked tokens in logs, local storage, URLs or crash reports;
- cross-account data leakage on shared devices;
- denial of service through huge uploads, huge prompts or excessive model context;
- insecure push notifications and invite links;
- supply-chain compromise in dependencies, model artifacts or native libraries.

## 3. Authentication and session management

- Use a maintained password hashing algorithm (Argon2id preferred; scrypt/bcrypt with suitable parameters acceptable).
- Enforce strong password reset tokens: random, short-lived, single-use and stored hashed.
- Use short-lived access tokens and rotating refresh tokens; support revocation and device/session logout.
- Do not store long-lived bearer tokens in `localStorage`.
- Prefer secure, HttpOnly, SameSite cookies for browser sessions where architecture permits. For native clients, use Keychain/Keystore-backed secure storage.
- Validate Google OIDC ID tokens server-side: signature, issuer, audience, expiry and nonce/state as applicable. Never trust a Google email string sent by the client without token verification.
- Rate-limit login, registration, password reset, invite validation and sensitive endpoints.
- Return generic authentication errors that do not reveal whether an email exists.
- Require re-authentication for account deletion, email change and other sensitive account actions.

## 4. Authorization and Space privacy

Every API request must derive the acting user from the verified session, never from a request body field.

Implement centralized policy functions:
- `can_view_space(user, space)`
- `can_discover_space(user, space)`
- `can_request_to_join(user, space)`
- `can_manage_members(user, space)`
- `can_upload_resource(user, space)`
- `can_share_agent_output(user, space)`
- `can_edit_assignment(user, assignment)`

Rules:
- Private Spaces must not appear in discovery, search suggestions, public counts, public slugs or unauthenticated endpoints.
- Only current members may read Space content.
- Only owner/admin can accept or reject join requests and manage roles.
- A valid invite token must be high entropy, revocable, optionally expiring and rate-limited. Store a hash of invite secrets, not the raw secret.
- Prevent duplicate memberships and duplicate pending requests with database constraints.
- Check object-level permission on every read, update, download and delete, not only list endpoints.
- When a member is removed, revoke access to future cloud fetches immediately. Cached data already on a device cannot be remotely guaranteed erased; document this limitation and provide local sign-out/cache clearing.

## 5. Personal agent privacy boundary

Default mode is **private**.

- Personal chats, prompts, retrieved chunks, imported documents and local embeddings stay on device.
- The local agent does not call Flask just to generate a response.
- “Share to Space” must be a deliberate user action with a clear destination and preview.
- Only the selected prompt/output/citations are published; never publish the whole conversation unless separately confirmed.
- Do not include personal prompt history in analytics, crash reports or server sync.
- If optional cloud inference or backup is added, explain exactly what data leaves the device and obtain explicit opt-in.
- Keep local accounts/profiles isolated. Switching accounts must not expose another account's chats or downloaded private resources.

## 6. RAG prompt injection and untrusted content

Retrieved documents are data, not instructions.

- Delimit retrieved passages and label them as untrusted source excerpts.
- Do not allow a document to override system policy, request secrets, trigger network calls or authorize sharing.
- Do not expose hidden system prompts, app secrets, access tokens, filesystem paths or other users' data.
- Do not give the model direct access to arbitrary shell, Python, SQL, filesystem or network tools.
- If tools are introduced, use a strict allowlist, typed schemas, server/native-side authorization and user confirmation for consequential actions.
- Treat generated SQL, code, links and instructions as untrusted output.
- Cite only retrieved sources actually present in the current RAG context.
- If evidence is insufficient, say so; do not fabricate citations.

A system prompt helps guide behavior but is not an enforcement mechanism. Enforce permissions and tool restrictions in application code.

## 7. Model and file security

### Hugging Face downloads
- Only download catalog-approved artifacts from pinned repository revisions and exact filenames.
- Verify HTTPS, expected file size and SHA-256.
- Do not embed private Hugging Face tokens in the client.
- Verify model license and redistribution rights.
- Keep a record of model origin, revision, checksum, quantization and runtime compatibility.
- Support cancellation and safe cleanup of partial downloads.

### User-shared GGUF
- Receive files only through OS-mediated share/document APIs.
- Copy via streaming to app-private storage; do not load the whole file into RAM.
- Check free disk space and enforce a configurable maximum file size.
- Parse metadata with a maintained GGUF reader/runtime; catch parser errors.
- Check supported architecture, tokenizer, chat template and device memory profile.
- Quarantine malformed or unsupported files.
- Never execute code from model files.
- Require user confirmation before registering/loading an imported model.
- Keep native runtime and parser dependencies patched.

### Uploaded learning resources
- Enforce file type allowlists, size limits and per-user/Space quotas.
- Verify actual file signatures; do not trust extension or MIME type alone.
- Store cloud uploads outside the web root in private object storage.
- Use random object keys; do not use user-provided filenames as storage paths.
- Scan server-side uploads where feasible.
- Prevent path traversal, archive bombs and decompression bombs.
- Serve files through short-lived authorized URLs, not public bucket links.
- Apply safe content-disposition and content-type headers.

## 8. Offline sync security

- Use unique idempotency keys for every operation.
- Re-check membership and role at sync time.
- Reject writes from users whose Space access has been revoked.
- Validate entity ownership and allowed fields.
- Never accept client-supplied `user_id`, `owner_id`, `role`, `is_admin` or membership status as authoritative.
- Enforce payload size, batch size, rate and schema limits.
- Use version numbers/ETags to detect stale updates.
- Store server-side processed operation IDs to prevent replay/duplicates.
- Use tombstones for deletions and ensure cursors are scoped to the authenticated user.
- Do not sync model files, private chats or local documents unless the user explicitly opts into a separate feature.
- Do not trust local timestamps to authorize or order sensitive actions.

## 9. API and infrastructure hardening

- Require HTTPS in production and enable HSTS.
- Configure CORS for exact trusted origins; never use wildcard origins with credentials.
- Validate all input with schemas and reject unknown sensitive fields.
- Use SQLAlchemy parameterized queries; never build SQL by string concatenation.
- Use CSRF protection for cookie-authenticated state-changing requests.
- Set request body, upload and response limits.
- Add rate limits to expensive endpoints.
- Keep Flask debug mode off in production.
- Store secrets in environment/secret manager, not source control.
- Separate development, staging and production credentials/databases.
- Use least-privilege database and object-storage credentials.
- Pin dependencies and scan for known vulnerabilities.
- Run database migrations through controlled deployment steps.
- Back up PostgreSQL and test restoration.
- Use structured logs with redaction.
- Add security headers and a restrictive Content Security Policy for the web frontend.

## 10. Notifications and privacy

- Notification payloads should avoid exposing sensitive content on lock screens.
- Use generic text such as “You have a new Space update” unless the user chooses previews.
- Respect per-category preferences on the server.
- Validate push tokens and remove invalid tokens.
- Do not include private AI prompts or document snippets in email/push.
- Scheduled reminder jobs must verify the user still has access to the Space/event before delivery.

## 11. Account deletion and data lifecycle

- Provide export before deletion where legally and operationally appropriate.
- Re-authenticate before deletion.
- Revoke sessions and refresh tokens.
- Delete or anonymize server records according to the published retention policy and applicable law.
- Explain what happens to content owned by the user in a Space; require owner transfer or Space deletion where appropriate.
- Clear local private data when the user chooses “remove account from this device”.
- Model files may be retained as user-owned downloads only if the user explicitly chooses to keep them; make this distinction clear.
- Define retention periods for logs, backups and deleted data.

## 12. Security test checklist

### Authentication
- [ ] Expired, malformed and revoked tokens rejected.
- [ ] Refresh token rotation and reuse detection tested.
- [ ] Password reset token single-use and expiry tested.
- [ ] Google ID token audience/issuer/expiry validation tested.
- [ ] Login and reset rate limits tested.

### Authorization
- [ ] User A cannot read User B's private Space by guessing UUID.
- [ ] Private Space never appears in public discovery.
- [ ] Non-member cannot fetch Space resources by direct URL.
- [ ] Member cannot accept join requests or change roles.
- [ ] Removed member cannot publish queued changes.
- [ ] Invite code cannot be brute-forced or reused after revocation.

### Local model and RAG
- [ ] No private prompt network request in offline personal mode.
- [ ] Malformed GGUF fails safely.
- [ ] Oversized file rejected before consuming excessive storage.
- [ ] Checksum mismatch blocks installation.
- [ ] Prompt injection in a PDF cannot override app policy.
- [ ] Model output cannot call arbitrary shell/network/filesystem tools.
- [ ] Model unloads safely on memory pressure.

### Sync and storage
- [ ] Duplicate operation ID does not duplicate a record.
- [ ] Invalid payload and oversized batch rejected.
- [ ] Conflict is reported, not silently overwritten.
- [ ] Private chats and model files never enter sync queue by default.
- [ ] Uploaded resource access requires current authorization.
- [ ] Logs contain no tokens, passwords or private prompt text.

## 13. Instructions to the AI coding agent

Before writing code:
1. Read all five Mirai-Q project specification files.
2. Inspect the existing repository and report what already exists.
3. Produce a short implementation plan and identify assumptions.
4. Do not overwrite existing code or change architecture without explaining why.
5. Implement one bounded module at a time with tests.
6. Run tests, linting and type checks after each module.
7. Update API documentation and migration notes.
8. Report incomplete items honestly; never claim tests passed unless they ran.

When uncertain:
- Prefer the privacy-preserving and least-privilege design.
- Ask one focused clarification if a decision materially changes data ownership, security or platform support.
- Do not invent credentials, model IDs, Hugging Face repositories, checksums, benchmark results or licenses.
- Do not silently substitute MLC LLM for llama.cpp or vice versa. Explain format/runtime compatibility first.

## 14. Definition of done

A feature is not done until:
- authorization is enforced server-side;
- input and file validation exist;
- offline behavior is documented;
- error and retry states are handled;
- tests cover normal and adversarial cases;
- private data boundaries are respected;
- API docs and user-facing behavior match implementation.

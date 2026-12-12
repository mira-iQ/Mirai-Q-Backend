# Authorization model

Authorization is enforced server-side from the verified session. The client is
never trusted to supply a `user_id`, `role`, `owner_id` or `is_admin` value.

## Roles

| Role | Source | Capabilities |
|---|---|---|
| owner | `spaces.owner_id` (always resolves to owner) | full control, membership management, owner transfer, Space deletion |
| admin | active membership with `role=admin` | manage members and join requests, manage collaboration content |
| member | active membership with `role=member` | read Space content, upload resources, submit assignments, share AI outputs, create assignments/sessions where allowed |
| non-member | no active membership | may discover public Spaces and request to join; no content access |

Only `status=active` memberships grant access. Removed or left memberships are
ignored immediately, so revoked users cannot publish queued sync operations.

## Policy functions

All Space access goes through `app/policies/space_policies.py`:

| Function | Rule |
|---|---|
| `can_discover_space` | Space is public, not archived and not deleted |
| `can_view_space` | Caller has an active role (owner/admin/member) and Space is not deleted |
| `can_request_to_join` | Space is discoverable and caller has no active role |
| `can_manage_members` | Caller is owner or admin |
| `can_upload_resource` | Caller is an active member and Space is not archived |
| `can_share_agent_output` | Caller is an active member and Space is not archived |
| `can_edit_assignment` | Caller is a manager or the assignment creator, with an active role |

## Privacy rules

- Private Spaces never appear in discovery, search, public counts or
  unauthenticated responses. `can_discover_space` returns `False` for them.
- Space content (resources, assignments, sessions, shared AI runs) requires an
  active membership.
- Object-level authorization is checked on direct reads, updates, downloads and
  deletes, not only on list endpoints.
- Archived Spaces are read-only: members can still view prior content but cannot
  upload or share new content, and the Space is not discoverable.
- Deleted Spaces are invisible to everyone.

## Personal agent boundary

The policies in this module govern **cloud-shared** Space data only. Private
personal agent data (conversations, prompts, local documents, embeddings) never
reaches this API by default and is not subject to Space membership. Publishing a
local result is a separate, explicit action guarded by `can_share_agent_output`.

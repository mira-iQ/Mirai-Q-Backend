"""Shared domain constants.

Values are plain strings so they remain portable across databases and easy to
serialize. Keep these in sync with the policy and sync operation registries.
"""

from __future__ import annotations

# Membership roles (highest privilege first)
ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLE_MEMBER = "member"
SPACE_ROLES = (ROLE_OWNER, ROLE_ADMIN, ROLE_MEMBER)
MANAGER_ROLES = (ROLE_OWNER, ROLE_ADMIN)

# Membership status
MEMBERSHIP_ACTIVE = "active"
MEMBERSHIP_LEFT = "left"
MEMBERSHIP_REMOVED = "removed"
MEMBERSHIP_STATUSES = (MEMBERSHIP_ACTIVE, MEMBERSHIP_LEFT, MEMBERSHIP_REMOVED)

# Join request state machine
JOIN_PENDING = "pending"
JOIN_ACCEPTED = "accepted"
JOIN_REJECTED = "rejected"
JOIN_CANCELLED = "cancelled"
JOIN_STATUSES = (JOIN_PENDING, JOIN_ACCEPTED, JOIN_REJECTED, JOIN_CANCELLED)

# Sync operation results
SYNC_APPLIED = "applied"
SYNC_CONFLICT = "conflict"
SYNC_REJECTED = "rejected"
SYNC_DUPLICATE = "duplicate"

# Change-log scopes
SCOPE_SPACE = "space"
SCOPE_USER = "user"

# Change-log operations
CHANGE_CREATE = "create"
CHANGE_UPDATE = "update"
CHANGE_DELETE = "delete"

# Notification categories
NOTIFICATION_SPACE_ACTIVITY = "space_activity"
NOTIFICATION_JOIN_REQUEST = "join_request"
NOTIFICATION_AI_TASK = "ai_task"
NOTIFICATION_ASSIGNMENT_REMINDER = "assignment_reminder"
NOTIFICATION_STUDY_REMINDER = "study_reminder"
NOTIFICATION_CATEGORIES = (
    NOTIFICATION_SPACE_ACTIVITY,
    NOTIFICATION_JOIN_REQUEST,
    NOTIFICATION_AI_TASK,
    NOTIFICATION_ASSIGNMENT_REMINDER,
    NOTIFICATION_STUDY_REMINDER,
)

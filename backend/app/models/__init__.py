"""ORM model registry.

Importing this package registers every model on the shared SQLAlchemy
metadata, which is required for migrations, ``create_all`` and relationship
resolution.
"""

from .assignment import Assignment, AssignmentSubmission
from .base import (
    GUID,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDMixin,
    VersionMixin,
    bump_version,
    ensure_utc,
    utcnow,
)
from .device import Device
from .join_request import JoinRequest
from .membership import Membership
from .notification import Notification, NotificationPreference
from .resource import Resource
from .shared_agent_run import SharedAgentRun
from .space import Space
from .study_session import StudySession
from .sync import ChangeLog, SyncEvent
from .tokens import RefreshToken, TokenBlocklist
from .user import User

__all__ = [
    "Assignment",
    "AssignmentSubmission",
    "ChangeLog",
    "Device",
    "GUID",
    "JoinRequest",
    "Membership",
    "Notification",
    "NotificationPreference",
    "RefreshToken",
    "Resource",
    "SharedAgentRun",
    "SoftDeleteMixin",
    "Space",
    "StudySession",
    "SyncEvent",
    "TimestampMixin",
    "TokenBlocklist",
    "UUIDMixin",
    "User",
    "VersionMixin",
    "bump_version",
    "ensure_utc",
    "utcnow",
]

"""Append-only change log used by offline clients to catch up.

Writers add entries in the same transaction as the mutation they describe, so
no change is acknowledged without a corresponding log row. Readers only see
entries scoped to their own user record or to Spaces they currently belong to.
"""

from __future__ import annotations

from sqlalchemy import and_, or_, select

from ..extensions import db
from ..models import ChangeLog, Membership
from ..models.base import ensure_utc
from ..models.constants import MEMBERSHIP_ACTIVE, SCOPE_SPACE, SCOPE_USER


def record_change(
    *,
    scope_type: str,
    scope_id,
    entity_type: str,
    entity_id: str,
    operation: str,
    version: int | None = None,
    space_id=None,
    actor_id=None,
    payload: dict | None = None,
) -> ChangeLog:
    entry = ChangeLog(
        scope_type=scope_type,
        scope_id=scope_id,
        space_id=space_id,
        entity_type=entity_type,
        entity_id=str(entity_id),
        operation=operation,
        version=version,
        actor_id=actor_id,
        payload=payload or {},
    )
    db.session.add(entry)
    return entry


def record_space_change(
    space_id,
    *,
    entity_type: str,
    entity_id,
    operation: str,
    version: int | None = None,
    actor_id=None,
    payload: dict | None = None,
) -> ChangeLog:
    return record_change(
        scope_type=SCOPE_SPACE,
        scope_id=space_id,
        space_id=space_id,
        entity_type=entity_type,
        entity_id=str(entity_id),
        operation=operation,
        version=version,
        actor_id=actor_id,
        payload=payload,
    )


def record_user_change(
    user_id,
    *,
    entity_type: str,
    entity_id,
    operation: str,
    version: int | None = None,
    space_id=None,
    actor_id=None,
    payload: dict | None = None,
) -> ChangeLog:
    return record_change(
        scope_type=SCOPE_USER,
        scope_id=user_id,
        space_id=space_id,
        entity_type=entity_type,
        entity_id=str(entity_id),
        operation=operation,
        version=version,
        actor_id=actor_id,
        payload=payload,
    )


def serialize_change(entry: ChangeLog) -> dict:
    created_at = ensure_utc(entry.created_at)
    return {
        "seq": entry.seq,
        "scope": entry.scope_type,
        "space_id": str(entry.space_id) if entry.space_id else None,
        "entity_type": entry.entity_type,
        "entity_id": entry.entity_id,
        "operation": entry.operation,
        "version": entry.version,
        "payload": entry.payload or {},
        "created_at": created_at.isoformat().replace("+00:00", "Z")
        if created_at
        else None,
    }


def pull_changes(user, after_sequence: int, limit: int):
    member_space_ids = select(Membership.space_id).where(
        Membership.user_id == user.id,
        Membership.status == MEMBERSHIP_ACTIVE,
    )
    stmt = (
        select(ChangeLog)
        .where(
            ChangeLog.seq > after_sequence,
            or_(
                and_(
                    ChangeLog.scope_type == SCOPE_USER,
                    ChangeLog.scope_id == user.id,
                ),
                and_(
                    ChangeLog.scope_type == SCOPE_SPACE,
                    ChangeLog.space_id.in_(member_space_ids),
                ),
            ),
        )
        .order_by(ChangeLog.seq.asc())
        .limit(limit + 1)
    )
    entries = list(db.session.scalars(stmt).all())
    has_more = len(entries) > limit
    entries = entries[:limit]
    next_sequence = entries[-1].seq if entries else after_sequence
    return entries, has_more, next_sequence

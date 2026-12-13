"""Batch processing for offline sync operations.

Every operation is applied, committed and acknowledged independently, matching
the documented per-operation result policy. A unique ``operation_id`` receipt
makes retries idempotent: the stored result is replayed instead of running the
handler again. Operation payloads are never written to application logs.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import ChangeLog, SyncEvent, User
from ..sync import SyncConflict, SyncRejected, get_handler
from ..sync import handlers as _handlers  # noqa: F401  (registers handlers)
from ..sync.registry import conflict, rejected
from ..utils.sync_cursor import encode_cursor

logger = logging.getLogger(__name__)


def _find_event(operation_id: str) -> SyncEvent | None:
    return db.session.scalar(
        select(SyncEvent).where(SyncEvent.operation_id == operation_id)
    )


def _duplicate_result(event: SyncEvent) -> dict:
    result = dict(event.result or {})
    result["duplicate"] = True
    return result


def _entity_type(operation_type: str) -> str:
    return operation_type.split(".", 1)[0][:40]


def _store_result(
    user: User, device_id: str | None, operation: dict, result: dict
) -> dict:
    entity_id = operation.get("entity_id")
    event = SyncEvent(
        user_id=user.id,
        device_id=device_id,
        operation_id=operation["operation_id"],
        operation_type=operation["type"],
        entity_type=_entity_type(operation["type"]),
        entity_id=str(entity_id) if entity_id else None,
        state=result["status"],
        result=result,
    )
    db.session.add(event)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing = _find_event(operation["operation_id"])
        if existing is not None and existing.user_id == user.id:
            return _duplicate_result(existing)
        raise
    return result


def process_batch(user: User, device_id: str | None, operations: list[dict]) -> dict:
    results: list[dict] = []

    for operation in operations:
        operation_id = operation["operation_id"]
        existing = _find_event(operation_id)
        if existing is not None:
            if existing.user_id == user.id:
                results.append(_duplicate_result(existing))
            else:
                results.append(
                    {
                        "operation_id": operation_id,
                        "status": "rejected",
                        "server_version": None,
                        "entity": None,
                        "error": {
                            "code": "operation_id_conflict",
                            "message": "operation_id has already been used",
                        },
                    }
                )
            continue

        handler = get_handler(operation["type"])
        if handler is None:
            result = rejected(
                operation,
                code="unsupported_operation",
                message=f"Unsupported operation type: {operation['type']}",
            )
            results.append(_store_result(user, device_id, operation, result))
            continue

        try:
            result = handler(user, operation)
            results.append(_store_result(user, device_id, operation, result))
        except SyncConflict as exc:
            db.session.rollback()
            result = conflict(
                operation,
                message=exc.message,
                entity=exc.entity,
                server_version=exc.server_version,
            )
            results.append(_store_result(user, device_id, operation, result))
        except SyncRejected as exc:
            db.session.rollback()
            result = rejected(
                operation,
                code=exc.code,
                message=exc.message,
                details=exc.details,
            )
            results.append(_store_result(user, device_id, operation, result))
        except IntegrityError:
            db.session.rollback()
            existing = _find_event(operation_id)
            if existing is not None and existing.user_id == user.id:
                results.append(_duplicate_result(existing))
            else:
                result = rejected(
                    operation,
                    code="conflict",
                    message="The operation conflicts with existing data",
                )
                results.append(_store_result(user, device_id, operation, result))
        except Exception:  # pragma: no cover - defensive
            db.session.rollback()
            logger.exception(
                "sync operation failed: type=%s operation_id=%s",
                operation.get("type"),
                operation_id,
            )
            result = rejected(
                operation,
                code="internal_error",
                message="The operation could not be processed",
            )
            results.append(_store_result(user, device_id, operation, result))

    latest_sequence = db.session.scalar(select(func.max(ChangeLog.seq))) or 0
    return {
        "results": results,
        "server_cursor": encode_cursor(user.id, latest_sequence),
    }


def current_cursor(user: User) -> str:
    latest_sequence = db.session.scalar(select(func.max(ChangeLog.seq))) or 0
    return encode_cursor(user.id, latest_sequence)


__all__ = ["current_cursor", "process_batch"]

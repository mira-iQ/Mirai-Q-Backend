"""Offline sync operation registry and outcome helpers.

Handlers are registered by operation type (for example ``assignment.update``).
Each handler runs inside the batch processor's transaction and must not commit;
raising :class:`SyncConflict` or :class:`SyncRejected` aborts the operation.
"""

from __future__ import annotations

from collections.abc import Callable

HANDLERS: dict[str, Callable] = {}


def register(operation_type: str):
    def decorator(function):
        if operation_type in HANDLERS:
            raise RuntimeError(f"Duplicate sync handler for {operation_type}")
        HANDLERS[operation_type] = function
        return function

    return decorator


def get_handler(operation_type: str):
    return HANDLERS.get(operation_type)


class SyncConflict(Exception):
    """The client's base version is stale; the caller should merge manually."""

    def __init__(
        self,
        message: str = "The record has changed",
        *,
        entity: dict | None = None,
        server_version: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.entity = entity
        self.server_version = server_version


class SyncRejected(Exception):
    """The operation is not allowed or its payload is invalid."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "rejected",
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


def applied(
    operation: dict, *, entity: dict | None = None, server_version: int | None = None
) -> dict:
    return {
        "operation_id": operation["operation_id"],
        "status": "applied",
        "server_version": server_version,
        "entity": entity,
    }


def conflict(
    operation: dict,
    *,
    message: str,
    entity: dict | None = None,
    server_version: int | None = None,
) -> dict:
    return {
        "operation_id": operation["operation_id"],
        "status": "conflict",
        "server_version": server_version,
        "entity": entity,
        "error": {"code": "version_conflict", "message": message},
    }


def rejected(
    operation: dict,
    *,
    code: str,
    message: str,
    details: dict | None = None,
) -> dict:
    error = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {
        "operation_id": operation["operation_id"],
        "status": "rejected",
        "server_version": None,
        "entity": None,
        "error": error,
    }

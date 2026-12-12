"""Pagination helpers with bounded page sizes."""

from __future__ import annotations

from flask import request

from ..extensions import db

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def parse_pagination(args=None) -> tuple[int, int]:
    args = args or request.args
    try:
        page = int(args.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = int(args.get("per_page", DEFAULT_PAGE_SIZE))
    except (TypeError, ValueError):
        per_page = DEFAULT_PAGE_SIZE
    return max(1, page), min(max(1, per_page), MAX_PAGE_SIZE)


def paginate(stmt, page: int, per_page: int):
    """Return ``(items, meta)`` for a SQLAlchemy select statement."""
    pagination = db.paginate(stmt, page=page, per_page=per_page, error_out=False)
    meta = {
        "page": pagination.page,
        "per_page": pagination.per_page,
        "total": pagination.total,
        "pages": pagination.pages,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }
    return pagination.items, meta

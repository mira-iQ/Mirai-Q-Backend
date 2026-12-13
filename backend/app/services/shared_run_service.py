"""Publishing local AI results into a Space.

Sharing is always an explicit, member-initiated action. A retried share with the
same ``client_run_id`` returns the original record instead of duplicating it.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError

from ..errors import Conflict, Forbidden
from ..extensions import db
from ..models import SharedAgentRun, User
from ..models.constants import CHANGE_CREATE
from ..policies import can_share_agent_output
from ..repositories import SharedRunRepository
from ..schemas.shared_run import shared_run_schema
from ..utils.pagination import paginate
from .change_log_service import record_space_change
from .space_service import get_member_space


def list_runs(user: User, space_id: uuid.UUID, page: int, per_page: int):
    space = get_member_space(user, space_id)
    return paginate(SharedRunRepository.for_space(space.id), page, per_page)


def share_run(
    user: User, space_id: uuid.UUID, data: dict
) -> tuple[SharedAgentRun, bool]:
    space = get_member_space(user, space_id)
    if not can_share_agent_output(user, space):
        raise Forbidden("You cannot share AI output in this Space")

    existing = SharedRunRepository.get_by_client_run(
        space.id, data["client_run_id"]
    )
    if existing is not None:
        return existing, False

    run = SharedAgentRun(
        space_id=space.id,
        shared_by=user.id,
        client_run_id=data["client_run_id"],
        prompt=data["prompt"],
        output=data["output"],
        citations=data.get("citations") or [],
    )
    db.session.add(run)
    try:
        db.session.flush()
        record_space_change(
            space.id,
            entity_type="shared_agent_run",
            entity_id=run.id,
            operation=CHANGE_CREATE,
            actor_id=user.id,
            payload=shared_run_schema.dump(run),
        )
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        existing = SharedRunRepository.get_by_client_run(
            space.id, data["client_run_id"]
        )
        if existing is not None:
            return existing, False
        raise Conflict("Could not publish the shared run") from exc
    return run, True

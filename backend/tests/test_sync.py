"""Tests for offline sync batching, idempotency and change feeds."""

from __future__ import annotations

import uuid

from app.extensions import db
from app.models import Notification


def _setup(client, make_user):
    owner = make_user("owner")
    bob = make_user("bob")
    space = client.post(
        "/api/v1/spaces", headers=owner["headers"], json={"name": "Sync Space"}
    ).get_json()["space"]
    token = client.post(
        f"/api/v1/spaces/{space['id']}/invite", headers=owner["headers"]
    ).get_json()["token"]
    client.post(
        "/api/v1/spaces/join-by-invite",
        headers=bob["headers"],
        json={"token": token},
    )
    return owner, bob, space


def _operation(
    operation_type,
    entity_id=None,
    payload=None,
    base_version=None,
    operation_id=None,
):
    data = {
        "operation_id": operation_id or str(uuid.uuid4()),
        "type": operation_type,
        "payload": payload or {},
    }
    if entity_id is not None:
        data["entity_id"] = entity_id
    if base_version is not None:
        data["base_version"] = base_version
    return data


def _batch(client, headers, operations):
    return client.post(
        "/api/v1/sync/batch", headers=headers, json={"operations": operations}
    )


def test_batch_create_is_idempotent(client, make_user):
    owner, bob, space = _setup(client, make_user)
    assignment_id = str(uuid.uuid4())
    operation = _operation(
        "assignment.create",
        assignment_id,
        {"space_id": space["id"], "title": "Offline essay"},
    )

    first = _batch(client, owner["headers"], [operation])
    assert first.status_code == 200
    result = first.get_json()["results"][0]
    assert result["status"] == "applied"
    assert result["server_version"] == 1
    assert result["entity"]["title"] == "Offline essay"

    retry = _batch(client, owner["headers"], [operation])
    replayed = retry.get_json()["results"][0]
    assert replayed["status"] == "applied"
    assert replayed["duplicate"] is True
    assert replayed["entity"]["id"] == assignment_id

    listed = client.get(
        f"/api/v1/spaces/{space['id']}/assignments", headers=owner["headers"]
    ).get_json()
    assert listed["meta"]["total"] == 1


def test_stale_base_version_returns_conflict_and_server_entity(client, make_user):
    owner, bob, space = _setup(client, make_user)
    assignment = client.post(
        f"/api/v1/spaces/{space['id']}/assignments",
        headers=owner["headers"],
        json={"title": "Current title"},
    ).get_json()["assignment"]

    stale = _batch(
        client,
        owner["headers"],
        [
            _operation(
                "assignment.update",
                assignment["id"],
                {"title": "Stale title"},
                base_version=99,
            )
        ],
    ).get_json()["results"][0]

    assert stale["status"] == "conflict"
    assert stale["server_version"] == assignment["version"]
    assert stale["entity"]["title"] == "Current title"
    assert stale["error"]["code"] == "version_conflict"

    listed = client.get(
        f"/api/v1/spaces/{space['id']}/assignments", headers=owner["headers"]
    ).get_json()["assignments"]
    assert listed[0]["title"] == "Current title"


def test_membership_loss_rejects_queued_writes(client, make_user):
    owner, bob, space = _setup(client, make_user)

    members = client.get(
        f"/api/v1/spaces/{space['id']}/members", headers=owner["headers"]
    ).get_json()["members"]
    bob_membership = next(m for m in members if m["username"] == "bob")["id"]
    assert client.delete(
        f"/api/v1/spaces/{space['id']}/members/{bob_membership}",
        headers=owner["headers"],
    ).status_code == 200

    outcome = _batch(
        client,
        bob["headers"],
        [
            _operation(
                "assignment.create",
                str(uuid.uuid4()),
                {"space_id": space["id"], "title": "Queued while offline"},
            )
        ],
    ).get_json()["results"][0]
    assert outcome["status"] == "rejected"
    assert outcome["error"]["code"] == "forbidden"


def test_invalid_operations_are_rejected_without_blocking_the_batch(
    client, make_user
):
    owner, bob, space = _setup(client, make_user)

    results = _batch(
        client,
        owner["headers"],
        [
            _operation("unknown.type", str(uuid.uuid4()), {}),
            _operation(
                "assignment.create", str(uuid.uuid4()), {"space_id": space["id"]}
            ),
            _operation(
                "assignment.create",
                str(uuid.uuid4()),
                {"space_id": space["id"], "title": "Valid"},
            ),
        ],
    ).get_json()["results"]

    assert [r["status"] for r in results] == ["rejected", "rejected", "applied"]
    assert results[0]["error"]["code"] == "unsupported_operation"
    assert results[1]["error"]["code"] == "validation_failed"


def test_batch_size_and_payload_limits(client, make_user, app):
    owner, bob, space = _setup(client, make_user)

    too_many = [
        _operation("assignment.create", str(uuid.uuid4()), {"space_id": space["id"]})
        for _ in range(app.config["SYNC_MAX_BATCH_OPERATIONS"] + 1)
    ]
    assert _batch(client, owner["headers"], too_many).status_code == 422

    app.config["SYNC_MAX_PAYLOAD_BYTES"] = 20
    result = _batch(
        client,
        owner["headers"],
        [
            _operation(
                "assignment.create",
                str(uuid.uuid4()),
                {"space_id": space["id"], "title": "x" * 200},
            )
        ],
    )
    assert result.status_code == 422


def test_cursor_is_signed_and_user_scoped(client, make_user):
    owner, bob, space = _setup(client, make_user)
    cursor = client.get("/api/v1/sync/changes", headers=owner["headers"]).get_json()[
        "next_cursor"
    ]

    assert client.get(
        "/api/v1/sync/changes?cursor=not-a-cursor", headers=owner["headers"]
    ).status_code == 400
    assert client.get(
        f"/api/v1/sync/changes?cursor={cursor}", headers=bob["headers"]
    ).status_code == 400

    changes = client.get("/api/v1/sync/changes", headers=owner["headers"]).get_json()
    assert "space" in {change["entity_type"] for change in changes["changes"]}


def test_change_feed_paginates_with_opaque_cursor(client, make_user):
    owner, bob, space = _setup(client, make_user)
    for index in range(3):
        client.post(
            f"/api/v1/spaces/{space['id']}/assignments",
            headers=owner["headers"],
            json={"title": f"Task {index}"},
        )

    page = client.get(
        "/api/v1/sync/changes?limit=2", headers=owner["headers"]
    ).get_json()
    assert len(page["changes"]) == 2
    assert page["has_more"] is True

    rest = client.get(
        f"/api/v1/sync/changes?limit=10&cursor={page['next_cursor']}",
        headers=owner["headers"],
    ).get_json()
    assert rest["changes"]
    assert rest["has_more"] is False
    assert rest["changes"][0]["seq"] > page["changes"][-1]["seq"]


def test_delete_is_a_tombstone(client, make_user):
    owner, bob, space = _setup(client, make_user)
    assignment_id = str(uuid.uuid4())
    _batch(
        client,
        owner["headers"],
        [
            _operation(
                "assignment.create",
                assignment_id,
                {"space_id": space["id"], "title": "Temporary"},
            )
        ],
    )
    before = client.get("/api/v1/sync/changes", headers=bob["headers"]).get_json()[
        "next_cursor"
    ]

    deleted = _batch(
        client,
        owner["headers"],
        [
            _operation(
                "assignment.delete", assignment_id, {}, base_version=1
            )
        ],
    ).get_json()["results"][0]
    assert deleted["status"] == "applied"
    assert deleted["entity"]["deleted"] is True

    delta = client.get(
        f"/api/v1/sync/changes?cursor={before}", headers=bob["headers"]
    ).get_json()["changes"]
    assert [(c["entity_type"], c["operation"]) for c in delta] == [
        ("assignment", "delete")
    ]
    assert delta[0]["payload"]["deleted"] is True
    assert client.get(
        f"/api/v1/assignments/{assignment_id}", headers=owner["headers"]
    ).status_code == 404


def test_notification_read_is_monotonic_and_user_scoped(client, make_user, app):
    owner, bob, space = _setup(client, make_user)
    notification = Notification(
        user_id=uuid.UUID(bob["id"]),
        type="space_activity",
        payload={"space_id": space["id"]},
    )
    db.session.add(notification)
    db.session.commit()
    notification_id = str(notification.id)

    first = _batch(
        client,
        bob["headers"],
        [_operation("notification.read", notification_id, {})],
    ).get_json()["results"][0]
    assert first["status"] == "applied"
    assert first["entity"]["read_at"] is not None

    second = _batch(
        client,
        bob["headers"],
        [_operation("notification.read", notification_id, {})],
    ).get_json()["results"][0]
    assert second["status"] == "applied"
    assert second["entity"]["read_at"] == first["entity"]["read_at"]

    bob_changes = client.get("/api/v1/sync/changes", headers=bob["headers"]).get_json()
    assert "notification" in {
        change["entity_type"] for change in bob_changes["changes"]
    }
    owner_changes = client.get(
        "/api/v1/sync/changes", headers=owner["headers"]
    ).get_json()
    assert "notification" not in {
        change["entity_type"] for change in owner_changes["changes"]
    }

    assert _batch(
        client,
        bob["headers"],
        [_operation("notification.read", str(uuid.uuid4()), {})],
    ).get_json()["results"][0]["error"]["code"] == "not_found"


def test_sync_endpoints_require_authentication(client):
    assert client.post("/api/v1/sync/batch", json={"operations": []}).status_code == 401
    assert client.get("/api/v1/sync/changes").status_code == 401

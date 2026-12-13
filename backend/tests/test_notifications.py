"""Notification delivery, read state and preference tests."""

from __future__ import annotations


def _public_space(client, headers, name="Requests"):
    return client.post(
        "/api/v1/spaces", headers=headers, json={"name": name, "is_public": True}
    ).get_json()["space"]


def _request_join(client, headers, space_id):
    return client.post(
        f"/api/v1/spaces/{space_id}/join-requests", headers=headers
    ).get_json()["request"]


def test_join_requests_notify_managers_and_decisions_notify_the_requester(
    client, make_user
):
    owner = make_user("owner")
    bob = make_user("bob")
    space = _public_space(client, owner["headers"])

    request = _request_join(client, bob["headers"], space["id"])

    owner_notifications = client.get(
        "/api/v1/notifications", headers=owner["headers"]
    ).get_json()
    assert owner_notifications["meta"]["total"] == 1
    notification = owner_notifications["notifications"][0]
    assert notification["type"] == "join_request"
    assert notification["payload"]["username"] == "bob"
    assert notification["payload"]["join_request_id"] == request["id"]

    assert client.get(
        "/api/v1/notifications", headers=bob["headers"]
    ).get_json()["meta"]["total"] == 0

    client.post(
        f"/api/v1/join-requests/{request['id']}/decision",
        headers=owner["headers"],
        json={"decision": "accept"},
    )
    bob_notifications = client.get(
        "/api/v1/notifications", headers=bob["headers"]
    ).get_json()
    assert bob_notifications["meta"]["total"] == 1
    assert bob_notifications["notifications"][0]["payload"]["status"] == "accepted"


def test_mark_read_is_idempotent_and_scoped_to_the_recipient(client, make_user):
    owner = make_user("owner")
    bob = make_user("bob")
    space = _public_space(client, owner["headers"])
    _request_join(client, bob["headers"], space["id"])

    notification = client.get(
        "/api/v1/notifications", headers=owner["headers"]
    ).get_json()["notifications"][0]

    first = client.patch(
        f"/api/v1/notifications/{notification['id']}", headers=owner["headers"]
    )
    assert first.status_code == 200
    read_at = first.get_json()["notification"]["read_at"]
    assert read_at is not None

    second = client.patch(
        f"/api/v1/notifications/{notification['id']}", headers=owner["headers"]
    )
    assert second.status_code == 200
    assert second.get_json()["notification"]["read_at"] == read_at

    assert client.patch(
        f"/api/v1/notifications/{notification['id']}", headers=bob["headers"]
    ).status_code == 404

    unread = client.get(
        "/api/v1/notifications?unread=true", headers=owner["headers"]
    ).get_json()
    assert unread["meta"]["total"] == 0

    changed = client.get("/api/v1/sync/changes", headers=owner["headers"]).get_json()
    assert "notification" in {change["entity_type"] for change in changed["changes"]}


def test_preferences_default_to_enabled_and_can_disable_in_app_delivery(
    client, make_user
):
    owner = make_user("owner")
    bob = make_user("bob")

    defaults = client.get(
        "/api/v1/notifications/preferences", headers=owner["headers"]
    ).get_json()["preferences"]
    assert len(defaults) == 5
    assert all(item["in_app_enabled"] for item in defaults)

    updated = client.patch(
        "/api/v1/notifications/preferences",
        headers=owner["headers"],
        json={
            "preferences": [
                {"category": "join_request", "in_app_enabled": False}
            ]
        },
    )
    assert updated.status_code == 200
    by_category = {
        item["category"]: item for item in updated.get_json()["preferences"]
    }
    assert by_category["join_request"]["in_app_enabled"] is False
    assert by_category["join_request"]["email_enabled"] is True

    space = _public_space(client, owner["headers"])
    _request_join(client, bob["headers"], space["id"])
    assert client.get(
        "/api/v1/notifications", headers=owner["headers"]
    ).get_json()["meta"]["total"] == 0

    assert client.patch(
        "/api/v1/notifications/preferences",
        headers=owner["headers"],
        json={"preferences": [{"category": "not_a_category", "in_app_enabled": False}]},
    ).status_code == 422


def test_notifications_can_be_filtered_by_category(client, make_user):
    owner = make_user("owner")
    bob = make_user("bob")
    space = _public_space(client, owner["headers"])
    _request_join(client, bob["headers"], space["id"])

    matching = client.get(
        "/api/v1/notifications?category=join_request", headers=owner["headers"]
    ).get_json()
    assert matching["meta"]["total"] == 1

    other = client.get(
        "/api/v1/notifications?category=study_reminder", headers=owner["headers"]
    ).get_json()
    assert other["meta"]["total"] == 0


def test_notification_endpoints_require_auth(client):
    assert client.get("/api/v1/notifications").status_code == 401
    assert client.get("/api/v1/notifications/preferences").status_code == 401

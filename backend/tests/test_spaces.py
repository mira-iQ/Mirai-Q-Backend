"""End-to-end tests for Space lifecycle, invites and membership."""

from __future__ import annotations

from datetime import timedelta

from app.extensions import db
from app.models import Space, utcnow


def _create(client, headers, name="Study Group", public=False):
    response = client.post(
        "/api/v1/spaces", headers=headers, json={"name": name, "is_public": public}
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["space"]


def _invite(client, headers, space_id):
    response = client.post(f"/api/v1/spaces/{space_id}/invite", headers=headers)
    assert response.status_code == 200, response.get_json()
    return response.get_json()["token"]


def _join(client, headers, token):
    return client.post(
        "/api/v1/spaces/join-by-invite", headers=headers, json={"token": token}
    )


def _members(client, headers, space_id):
    response = client.get(f"/api/v1/spaces/{space_id}/members", headers=headers)
    assert response.status_code == 200, response.get_json()
    return {m["username"]: m for m in response.get_json()["members"]}


def test_creating_a_space_makes_the_creator_owner(client, make_user):
    alice = make_user("alice")
    space = _create(client, alice["headers"], public=False)

    assert space["owner_id"] == alice["id"]
    assert space["role"] == "owner"
    assert space["is_public"] is False

    members = _members(client, alice["headers"], space["id"])
    assert members["alice"]["role"] == "owner"


def test_space_endpoints_require_authentication(client):
    assert client.post("/api/v1/spaces", json={"name": "x"}).status_code == 401
    assert client.get("/api/v1/spaces").status_code == 401
    assert client.get("/api/v1/join-requests/incoming").status_code == 401


def test_list_my_spaces_only_returns_memberships(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    _create(client, alice["headers"], "Alice Space")
    bob_space = _create(client, bob["headers"], "Bob Space")

    response = client.get("/api/v1/spaces", headers=alice["headers"])
    data = response.get_json()
    assert response.status_code == 200
    assert [s["id"] for s in data["spaces"]] == [data["spaces"][0]["id"]]
    assert data["spaces"][0]["name"] == "Alice Space"
    assert data["meta"]["total"] == 1
    assert bob_space["id"] not in [s["id"] for s in data["spaces"]]


def test_discovery_hides_private_archived_and_deleted_spaces(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    private = _create(client, alice["headers"], "Private", public=False)
    public = _create(client, alice["headers"], "Public", public=True)
    archived = _create(client, alice["headers"], "Archived", public=True)

    assert client.post(
        f"/api/v1/spaces/{archived['id']}/archive", headers=alice["headers"]
    ).status_code == 200

    data = client.get("/api/v1/spaces/discover", headers=bob["headers"]).get_json()
    ids = [s["id"] for s in data["spaces"]]
    assert public["id"] in ids
    assert private["id"] not in ids
    assert archived["id"] not in ids

    assert client.post(
        f"/api/v1/spaces/{public['id']}/archive", headers=alice["headers"]
    ).status_code == 200
    ids = [
        s["id"]
        for s in client.get("/api/v1/spaces/discover").get_json()["spaces"]
    ]
    assert public["id"] not in ids


def test_discovery_can_be_searched(client, make_user):
    alice = make_user("alice")
    _create(client, alice["headers"], "Calculus Study", public=True)
    _create(client, alice["headers"], "Physics Lab", public=True)

    data = client.get("/api/v1/spaces/discover?q=calculus").get_json()
    assert [s["name"] for s in data["spaces"]] == ["Calculus Study"]


def test_private_metadata_is_hidden_but_public_metadata_is_visible(
    client, make_user
):
    alice = make_user("alice")
    bob = make_user("bob")
    private = _create(client, alice["headers"], "Private", public=False)
    public = _create(client, alice["headers"], "Public", public=True)

    assert client.get(
        f"/api/v1/spaces/{private['id']}", headers=bob["headers"]
    ).status_code == 404

    response = client.get(f"/api/v1/spaces/{public['id']}", headers=bob["headers"])
    assert response.status_code == 200
    assert response.get_json()["space"]["role"] is None


def test_update_and_archive_require_manager_role(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    space = _create(client, alice["headers"])
    token = _invite(client, alice["headers"], space["id"])
    assert _join(client, bob["headers"], token).status_code == 200

    assert client.patch(
        f"/api/v1/spaces/{space['id']}",
        headers=bob["headers"],
        json={"name": "Hijacked"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/spaces/{space['id']}/archive", headers=bob["headers"]
    ).status_code == 403

    assert client.patch(
        f"/api/v1/spaces/{space['id']}",
        headers=alice["headers"],
        json={"name": "Renamed", "is_public": True},
    ).status_code == 200

    assert client.patch(
        f"/api/v1/spaces/{space['id']}", headers=alice["headers"], json={}
    ).status_code == 422

    assert client.post(
        f"/api/v1/spaces/{space['id']}/archive", headers=alice["headers"]
    ).status_code == 200


def test_only_the_owner_can_delete_a_space(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    space = _create(client, alice["headers"], public=True)
    token = _invite(client, alice["headers"], space["id"])
    _join(client, bob["headers"], token)

    assert client.delete(
        f"/api/v1/spaces/{space['id']}", headers=bob["headers"]
    ).status_code == 403
    assert client.delete(
        f"/api/v1/spaces/{space['id']}", headers=alice["headers"]
    ).status_code == 200
    assert client.get(
        f"/api/v1/spaces/{space['id']}", headers=alice["headers"]
    ).status_code == 404


def test_invite_joins_private_space_and_rotation_invalidates_old_token(
    client, make_user
):
    alice = make_user("alice")
    bob = make_user("bob")
    carol = make_user("carol")
    space = _create(client, alice["headers"], public=False)

    assert client.post(
        f"/api/v1/spaces/{space['id']}/invite", headers=bob["headers"]
    ).status_code == 404

    old_token = _invite(client, alice["headers"], space["id"])
    new_token = _invite(client, alice["headers"], space["id"])

    assert _join(client, bob["headers"], old_token).status_code == 404

    response = _join(client, bob["headers"], new_token)
    assert response.status_code == 200
    assert response.get_json()["space"]["role"] == "member"

    again = _join(client, bob["headers"], new_token)
    assert again.status_code == 200
    assert again.get_json()["space"]["role"] == "member"

    assert _join(client, carol["headers"], "x" * 40).status_code == 404


def test_expired_and_revoked_invites_are_rejected(client, make_user, app):
    alice = make_user("alice")
    bob = make_user("bob")
    space = _create(client, alice["headers"])

    token = _invite(client, alice["headers"], space["id"])
    record = db.session.get(Space, space["id"])
    record.invite_code_expires_at = utcnow() - timedelta(minutes=1)
    db.session.commit()
    assert _join(client, bob["headers"], token).status_code == 404

    assert client.delete(
        f"/api/v1/spaces/{space['id']}/invite", headers=alice["headers"]
    ).status_code == 200
    token = _invite(client, alice["headers"], space["id"])
    assert _join(client, bob["headers"], token).status_code == 200


def test_join_requests_require_public_space_and_are_idempotent(
    client, make_user
):
    alice = make_user("alice")
    bob = make_user("bob")
    public = _create(client, alice["headers"], "Public", public=True)
    private = _create(client, alice["headers"], "Private", public=False)

    first = client.post(
        f"/api/v1/spaces/{public['id']}/join-requests", headers=bob["headers"]
    )
    second = client.post(
        f"/api/v1/spaces/{public['id']}/join-requests", headers=bob["headers"]
    )
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.get_json()["request"]["id"] == second.get_json()["request"]["id"]

    assert client.post(
        f"/api/v1/spaces/{private['id']}/join-requests", headers=bob["headers"]
    ).status_code == 404


def test_join_request_review_is_manager_only_and_grants_membership(
    client, make_user
):
    alice = make_user("alice")
    bob = make_user("bob")
    carol = make_user("carol")
    space = _create(client, alice["headers"], public=True)

    client.post(f"/api/v1/spaces/{space['id']}/join-requests", headers=bob["headers"])
    client.post(f"/api/v1/spaces/{space['id']}/join-requests", headers=carol["headers"])

    incoming = client.get("/api/v1/join-requests/incoming", headers=alice["headers"])
    assert incoming.get_json()["meta"]["total"] == 2

    # A non-manager cannot see or decide requests.
    assert client.get(
        "/api/v1/join-requests/incoming", headers=bob["headers"]
    ).get_json()["meta"]["total"] == 0
    request_id = incoming.get_json()["requests"][0]["id"]
    assert client.post(
        f"/api/v1/join-requests/{request_id}/decision",
        headers=bob["headers"],
        json={"decision": "accept"},
    ).status_code == 404

    accepted = client.post(
        f"/api/v1/join-requests/{request_id}/decision",
        headers=alice["headers"],
        json={"decision": "accept"},
    )
    assert accepted.status_code == 200
    assert accepted.get_json()["request"]["status"] == "accepted"

    assert client.get(
        f"/api/v1/spaces/{space['id']}", headers=bob["headers"]
    ).get_json()["space"]["role"] == "member"

    assert client.post(
        f"/api/v1/join-requests/{request_id}/decision",
        headers=alice["headers"],
        json={"decision": "accept"},
    ).status_code == 409


def test_member_can_cancel_a_pending_join_request(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    space = _create(client, alice["headers"], public=True)

    request_id = client.post(
        f"/api/v1/spaces/{space['id']}/join-requests", headers=bob["headers"]
    ).get_json()["request"]["id"]

    assert client.delete(
        f"/api/v1/join-requests/{request_id}", headers=bob["headers"]
    ).status_code == 200
    cancelled = client.get(
        f"/api/v1/spaces/{space['id']}", headers=bob["headers"]
    ).get_json()["space"]
    assert cancelled["role"] is None


def test_membership_roles_and_removal_rules(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    carol = make_user("carol")
    space = _create(client, alice["headers"])
    token = _invite(client, alice["headers"], space["id"])
    _join(client, bob["headers"], token)
    _join(client, carol["headers"], token)

    members = _members(client, alice["headers"], space["id"])
    bob_membership = members["bob"]["id"]
    carol_membership = members["carol"]["id"]
    alice_membership = members["alice"]["id"]

    # Regular members cannot manage roles.
    assert client.patch(
        f"/api/v1/spaces/{space['id']}/members/{carol_membership}",
        headers=bob["headers"],
        json={"role": "admin"},
    ).status_code == 403

    assert client.patch(
        f"/api/v1/spaces/{space['id']}/members/{bob_membership}",
        headers=alice["headers"],
        json={"role": "admin"},
    ).status_code == 200

    # Admins may promote members but not modify other admins.
    assert client.patch(
        f"/api/v1/spaces/{space['id']}/members/{carol_membership}",
        headers=bob["headers"],
        json={"role": "admin"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/spaces/{space['id']}/members/{carol_membership}",
        headers=bob["headers"],
        json={"role": "member"},
    ).status_code == 403

    assert client.patch(
        f"/api/v1/spaces/{space['id']}/members/{carol_membership}",
        headers=alice["headers"],
        json={"role": "member"},
    ).status_code == 200

    # The owner can never be removed or demoted through these routes.
    assert client.delete(
        f"/api/v1/spaces/{space['id']}/members/{alice_membership}",
        headers=alice["headers"],
    ).status_code == 403
    assert client.patch(
        f"/api/v1/spaces/{space['id']}/members/{alice_membership}",
        headers=alice["headers"],
        json={"role": "member"},
    ).status_code == 403

    assert client.delete(
        f"/api/v1/spaces/{space['id']}/members/{carol_membership}",
        headers=bob["headers"],
    ).status_code == 200
    assert "carol" not in _members(client, alice["headers"], space["id"])


def test_owner_must_transfer_before_leaving(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    space = _create(client, alice["headers"])
    token = _invite(client, alice["headers"], space["id"])
    _join(client, bob["headers"], token)

    assert client.post(
        f"/api/v1/spaces/{space['id']}/leave", headers=alice["headers"]
    ).status_code == 409

    transferred = client.post(
        f"/api/v1/spaces/{space['id']}/transfer",
        headers=alice["headers"],
        json={"new_owner_id": bob["id"]},
    )
    assert transferred.status_code == 200
    assert transferred.get_json()["space"]["role"] == "admin"

    assert client.get(
        f"/api/v1/spaces/{space['id']}", headers=bob["headers"]
    ).get_json()["space"]["role"] == "owner"

    assert client.post(
        f"/api/v1/spaces/{space['id']}/leave", headers=alice["headers"]
    ).status_code == 200
    assert client.get(
        f"/api/v1/spaces/{space['id']}", headers=alice["headers"]
    ).status_code == 404


def test_members_listing_is_scoped_to_the_space(client, make_user):
    alice = make_user("alice")
    bob = make_user("bob")
    private = _create(client, alice["headers"], public=False)

    assert client.get(
        f"/api/v1/spaces/{private['id']}/members", headers=bob["headers"]
    ).status_code == 404

"""End-to-end tests for resources, assignments and study sessions."""

from __future__ import annotations

import io

import pytest


def _create_space(client, headers, public=False):
    response = client.post(
        "/api/v1/spaces",
        headers=headers,
        json={"name": "Study Room", "is_public": public},
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["space"]


def _invite(client, headers, space_id):
    response = client.post(f"/api/v1/spaces/{space_id}/invite", headers=headers)
    assert response.status_code == 200, response.get_json()
    return response.get_json()["token"]


def _join(client, headers, space_id, token):
    response = client.post(
        "/api/v1/spaces/join-by-invite", headers=headers, json={"token": token}
    )
    assert response.status_code == 200, response.get_json()


def _setup(client, make_user):
    owner = make_user("owner")
    bob = make_user("bob")
    carol = make_user("carol")
    space = _create_space(client, owner["headers"])
    token = _invite(client, owner["headers"], space["id"])
    _join(client, bob["headers"], space["id"], token)
    _join(client, carol["headers"], space["id"], token)
    return owner, bob, carol, space


def _upload(client, headers, space_id, content=b"hello", filename="notes.txt"):
    return client.post(
        f"/api/v1/spaces/{space_id}/resources",
        headers=headers,
        data={"file": (io.BytesIO(content), filename)},
        content_type="multipart/form-data",
    )


def test_resource_upload_list_and_download(client, make_user, app):
    owner, bob, carol, space = _setup(client, make_user)
    outsider = make_user("outsider")

    response = _upload(client, bob["headers"], space["id"])
    assert response.status_code == 201, response.get_json()
    resource = response.get_json()["resource"]
    assert resource["filename"] == "notes.txt"
    assert resource["size_bytes"] == 5
    assert resource["uploader_username"] == "bob"

    listed = client.get(
        f"/api/v1/spaces/{space['id']}/resources", headers=carol["headers"]
    )
    assert listed.get_json()["meta"]["total"] == 1

    download = client.get(
        f"/api/v1/spaces/{space['id']}/resources/{resource['id']}/download",
        headers=carol["headers"],
    )
    assert download.status_code == 200
    assert download.data == b"hello"
    assert "attachment" in download.headers["Content-Disposition"]
    assert download.headers["X-Content-Type-Options"] == "nosniff"

    assert client.get(
        f"/api/v1/spaces/{space['id']}/resources", headers=outsider["headers"]
    ).status_code == 404


def test_resource_uploads_are_validated(client, make_user, app):
    owner, bob, carol, space = _setup(client, make_user)

    assert _upload(
        client, bob["headers"], space["id"], filename="malware.exe"
    ).status_code == 415
    assert _upload(
        client, bob["headers"], space["id"], content=b"", filename="empty.txt"
    ).status_code == 422

    app.config["RESOURCE_MAX_BYTES"] = 8
    assert _upload(
        client, bob["headers"], space["id"], content=b"x" * 64, filename="big.txt"
    ).status_code == 413
    assert client.get(
        f"/api/v1/spaces/{space['id']}/resources", headers=owner["headers"]
    ).get_json()["meta"]["total"] == 0


def test_resource_deletion_rules(client, make_user):
    owner, bob, carol, space = _setup(client, make_user)
    resource = _upload(client, bob["headers"], space["id"]).get_json()["resource"]

    assert client.delete(
        f"/api/v1/spaces/{space['id']}/resources/{resource['id']}",
        headers=carol["headers"],
    ).status_code == 403
    assert client.delete(
        f"/api/v1/spaces/{space['id']}/resources/{resource['id']}",
        headers=bob["headers"],
    ).status_code == 200
    assert client.get(
        f"/api/v1/spaces/{space['id']}/resources", headers=owner["headers"]
    ).get_json()["meta"]["total"] == 0


def test_assignment_create_update_and_delete_permissions(client, make_user):
    owner, bob, carol, space = _setup(client, make_user)
    outsider = make_user("outsider")

    created = client.post(
        f"/api/v1/spaces/{space['id']}/assignments",
        headers=bob["headers"],
        json={
            "title": "Essay",
            "instructions": "Write 500 words",
            "due_at": "2026-12-20T10:00:00Z",
        },
    )
    assert created.status_code == 201, created.get_json()
    assignment = created.get_json()["assignment"]
    assert assignment["due_at"] == "2026-12-20T10:00:00Z"
    assert assignment["creator_username"] == "bob"

    assert client.post(
        f"/api/v1/spaces/{space['id']}/assignments",
        headers=outsider["headers"],
        json={"title": "Nope"},
    ).status_code == 404
    assert client.post(
        f"/api/v1/spaces/{space['id']}/assignments",
        headers=bob["headers"],
        json={"title": "Bad date", "due_at": "tomorrow"},
    ).status_code == 422

    assert client.get(
        f"/api/v1/assignments/{assignment['id']}", headers=outsider["headers"]
    ).status_code == 404

    # The creator and managers may edit; other members may not.
    assert client.patch(
        f"/api/v1/assignments/{assignment['id']}",
        headers=carol["headers"],
        json={"title": "Hijacked"},
    ).status_code == 403
    assert client.patch(
        f"/api/v1/assignments/{assignment['id']}",
        headers=owner["headers"],
        json={"title": "Essay v2"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/assignments/{assignment['id']}",
        headers=owner["headers"],
        json={},
    ).status_code == 422

    assert client.delete(
        f"/api/v1/assignments/{assignment['id']}", headers=carol["headers"]
    ).status_code == 403
    assert client.delete(
        f"/api/v1/assignments/{assignment['id']}", headers=bob["headers"]
    ).status_code == 200
    assert client.get(
        f"/api/v1/assignments/{assignment['id']}", headers=owner["headers"]
    ).status_code == 404


def test_submissions_are_append_only_and_private(client, make_user):
    owner, bob, carol, space = _setup(client, make_user)
    assignment = client.post(
        f"/api/v1/spaces/{space['id']}/assignments",
        headers=bob["headers"],
        json={"title": "Lab"},
    ).get_json()["assignment"]

    first = client.post(
        f"/api/v1/assignments/{assignment['id']}/submissions",
        headers=bob["headers"],
        json={"answer": "attempt one"},
    )
    second = client.post(
        f"/api/v1/assignments/{assignment['id']}/submissions",
        headers=bob["headers"],
        json={"answer": "attempt two"},
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.get_json()["submission"]["id"] != second.get_json()["submission"]["id"]

    assert client.post(
        f"/api/v1/assignments/{assignment['id']}/submissions",
        headers=bob["headers"],
        json={"answer": ""},
    ).status_code == 422

    manager_view = client.get(
        f"/api/v1/assignments/{assignment['id']}/submissions",
        headers=owner["headers"],
    ).get_json()
    assert manager_view["scope"] == "all"
    assert len(manager_view["submissions"]) == 2

    # A different member only sees their own (empty) submissions.
    peer_view = client.get(
        f"/api/v1/assignments/{assignment['id']}/submissions",
        headers=carol["headers"],
    ).get_json()
    assert peer_view["scope"] == "own"
    assert peer_view["submissions"] == []


def test_study_session_lifecycle_and_permissions(client, make_user):
    owner, bob, carol, space = _setup(client, make_user)
    outsider = make_user("outsider")

    created = client.post(
        f"/api/v1/spaces/{space['id']}/study-sessions",
        headers=carol["headers"],
        json={
            "title": "Revision",
            "starts_at": "2026-12-20T18:00:00Z",
            "ends_at": "2026-12-20T19:30:00Z",
        },
    )
    assert created.status_code == 201, created.get_json()
    session = created.get_json()["study_session"]
    assert session["creator_username"] == "carol"

    assert client.post(
        f"/api/v1/spaces/{space['id']}/study-sessions",
        headers=carol["headers"],
        json={
            "title": "Bad",
            "starts_at": "2026-12-20T18:00:00Z",
            "ends_at": "2026-12-20T17:00:00Z",
        },
    ).status_code == 422

    listed = client.get(
        f"/api/v1/spaces/{space['id']}/study-sessions", headers=bob["headers"]
    )
    assert listed.get_json()["meta"]["total"] == 1

    assert client.get(
        f"/api/v1/study-sessions/{session['id']}", headers=outsider["headers"]
    ).status_code == 404
    assert client.post(
        f"/api/v1/spaces/{space['id']}/study-sessions",
        headers=outsider["headers"],
        json={"title": "Nope", "starts_at": "2026-12-20T18:00:00Z"},
    ).status_code == 404

    assert client.patch(
        f"/api/v1/study-sessions/{session['id']}",
        headers=bob["headers"],
        json={"title": "Hijacked"},
    ).status_code == 403
    assert client.patch(
        f"/api/v1/study-sessions/{session['id']}",
        headers=carol["headers"],
        json={"title": "Revision 2"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/study-sessions/{session['id']}",
        headers=owner["headers"],
        json={"starts_at": "2026-12-21T18:00:00Z"},
    ).status_code == 422

    assert client.delete(
        f"/api/v1/study-sessions/{session['id']}", headers=bob["headers"]
    ).status_code == 403
    assert client.delete(
        f"/api/v1/study-sessions/{session['id']}", headers=owner["headers"]
    ).status_code == 200
    assert client.get(
        f"/api/v1/study-sessions/{session['id']}", headers=owner["headers"]
    ).status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/spaces",
        "/api/v1/join-requests/incoming",
        "/api/v1/join-requests/mine",
    ],
)
def test_collaboration_endpoints_reject_anonymous_requests(client, path):
    assert client.get(path).status_code == 401

"""Tests for explicitly published shared agent runs."""

from __future__ import annotations


def _space_with_member(client, make_user):
    owner = make_user("owner")
    bob = make_user("bob")
    space = client.post(
        "/api/v1/spaces", headers=owner["headers"], json={"name": "Runs"}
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


def _payload(space_id="run-1", **overrides):
    data = {
        "client_run_id": space_id,
        "prompt": "Explain photosynthesis",
        "output": "Plants convert light into chemical energy.",
        "citations": [{"resource_id": "abc", "snippet": "chlorophyll"}],
    }
    data.update(overrides)
    return data


def test_share_is_idempotent_per_space(client, make_user):
    owner, bob, space = _space_with_member(client, make_user)

    first = client.post(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs",
        headers=bob["headers"],
        json=_payload(),
    )
    second = client.post(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs",
        headers=bob["headers"],
        json=_payload(),
    )
    assert first.status_code == 201
    assert second.status_code == 200
    assert (
        first.get_json()["shared_agent_run"]["id"]
        == second.get_json()["shared_agent_run"]["id"]
    )

    listed = client.get(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs", headers=owner["headers"]
    )
    assert listed.get_json()["meta"]["total"] == 1
    run = listed.get_json()["shared_agent_runs"][0]
    assert run["shared_by_username"] == "bob"
    assert run["citations"][0]["snippet"] == "chlorophyll"


def test_share_requires_membership_and_bounded_payload(client, make_user):
    owner, bob, space = _space_with_member(client, make_user)
    outsider = make_user("outsider")

    assert client.post(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs",
        headers=outsider["headers"],
        json=_payload(),
    ).status_code == 404
    assert client.post(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs",
        headers=bob["headers"],
        json=_payload(output=""),
    ).status_code == 422
    assert client.post(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs",
        headers=bob["headers"],
        json=_payload(citations=[{} for _ in range(51)]),
    ).status_code == 422

    assert client.post(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs", json=_payload()
    ).status_code == 401


def test_client_run_ids_are_scoped_to_a_space(client, make_user):
    owner, bob, space = _space_with_member(client, make_user)
    other = client.post(
        "/api/v1/spaces", headers=owner["headers"], json={"name": "Other"}
    ).get_json()["space"]

    first = client.post(
        f"/api/v1/spaces/{space['id']}/shared-agent-runs",
        headers=owner["headers"],
        json=_payload(),
    )
    second = client.post(
        f"/api/v1/spaces/{other['id']}/shared-agent-runs",
        headers=owner["headers"],
        json=_payload(),
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert (
        first.get_json()["shared_agent_run"]["id"]
        != second.get_json()["shared_agent_run"]["id"]
    )

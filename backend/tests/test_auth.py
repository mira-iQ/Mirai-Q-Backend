"""Authentication, token rotation and account security tests."""

from __future__ import annotations

import time

from tests.conftest import register_user


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_register_returns_user_and_tokens(client):
    response = register_user(client, username="Alice", email="Alice@Example.com")
    assert response.status_code == 201
    body = response.get_json()
    assert body["user"]["username"] == "alice"
    assert body["user"]["email"] == "alice@example.com"
    assert body["tokens"]["access_token"]
    assert body["tokens"]["refresh_token"]
    assert body["tokens"]["token_type"] == "Bearer"
    assert body["tokens"]["expires_in"] > 0


def test_register_duplicate_email_conflict(client):
    assert register_user(client, username="alice", email="same@example.com").status_code == 201
    response = register_user(client, username="bob", email="same@example.com")
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "conflict"


def test_register_rejects_weak_password(client):
    response = register_user(client, password="short")
    assert response.status_code == 422
    response = register_user(client, username="bob", password="alllettersonly")
    assert response.status_code == 422


def test_register_rejects_unknown_privilege_field(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "username": "mallory",
            "email": "mallory@example.com",
            "password": "Password123",
            "role": "admin",
        },
    )
    assert response.status_code == 422


def test_login_success_and_generic_failure(client, auth):
    ok = client.post(
        "/api/v1/auth/login",
        json={"identifier": auth["user"]["email"], "password": "Password123"},
    )
    assert ok.status_code == 200
    assert ok.get_json()["tokens"]["access_token"]

    wrong = client.post(
        "/api/v1/auth/login",
        json={"identifier": auth["user"]["email"], "password": "WrongPassword1"},
    )
    unknown = client.post(
        "/api/v1/auth/login",
        json={"identifier": "nobody@example.com", "password": "WrongPassword1"},
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.get_json() == unknown.get_json()


def test_me_requires_authentication(client):
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "authentication_required"


def test_me_read_and_profile_update(client, auth):
    response = client.get("/api/v1/me", headers=auth["headers"])
    assert response.status_code == 200
    assert response.get_json()["user"]["id"] == auth["id"]

    update = client.patch(
        "/api/v1/me",
        headers=auth["headers"],
        json={"username": "alice2", "avatar_url": "https://example.com/a.png"},
    )
    assert update.status_code == 200
    assert update.get_json()["user"]["username"] == "alice2"


def test_refresh_rotation_and_reuse_detection(client, auth):
    refresh = auth["tokens"]["refresh_token"]

    first = client.post("/api/v1/auth/refresh", headers=_bearer(refresh))
    assert first.status_code == 200
    rotated = first.get_json()["tokens"]

    # Reusing the old token is rejected and revokes the whole account.
    reuse = client.post("/api/v1/auth/refresh", headers=_bearer(refresh))
    assert reuse.status_code == 401

    # Even the freshly rotated token is now invalid.
    after = client.post("/api/v1/auth/refresh", headers=_bearer(rotated["refresh_token"]))
    assert after.status_code == 401

    # The previously valid access token was invalidated by the version bump.
    assert client.get("/api/v1/me", headers=auth["headers"]).status_code == 401


def test_logout_revokes_current_session(client, auth):
    response = client.post("/api/v1/auth/logout", headers=auth["headers"], json={})
    assert response.status_code == 200
    assert client.get("/api/v1/me", headers=auth["headers"]).status_code == 401
    refreshed = client.post(
        "/api/v1/auth/refresh", headers=_bearer(auth["tokens"]["refresh_token"])
    )
    assert refreshed.status_code == 401


def test_password_change_invalidates_old_access_token(client, auth):
    changed = client.post(
        "/api/v1/me/password",
        headers=auth["headers"],
        json={"current_password": "Password123", "new_password": "NewPassword123"},
    )
    assert changed.status_code == 200
    assert client.get("/api/v1/me", headers=auth["headers"]).status_code == 401

    new_headers = _bearer(changed.get_json()["tokens"]["access_token"])
    assert client.get("/api/v1/me", headers=new_headers).status_code == 200


def test_delete_account_requires_reauth_and_confirmation(client, auth):
    missing_confirm = client.delete(
        "/api/v1/me", headers=auth["headers"], json={"password": "Password123"}
    )
    assert missing_confirm.status_code == 422

    wrong_password = client.delete(
        "/api/v1/me",
        headers=auth["headers"],
        json={"password": "WrongPassword1", "confirm": True},
    )
    assert wrong_password.status_code == 401

    deleted = client.delete(
        "/api/v1/me",
        headers=auth["headers"],
        json={"password": "Password123", "confirm": True},
    )
    assert deleted.status_code == 200
    assert client.get("/api/v1/me", headers=auth["headers"]).status_code == 401


def test_session_listing_and_revocation(client, auth):
    sessions = client.get("/api/v1/me/sessions", headers=auth["headers"])
    assert sessions.status_code == 200
    entries = sessions.get_json()["sessions"]
    assert len(entries) == 1

    jti = entries[0]["jti"]
    revoke = client.delete(f"/api/v1/me/sessions/{jti}", headers=auth["headers"])
    assert revoke.status_code == 200
    again = client.delete(f"/api/v1/me/sessions/{jti}", headers=auth["headers"])
    assert again.status_code == 404


def test_google_login_requires_configured_verifier(app, client):
    app.config["GOOGLE_CLIENT_ID"] = None
    app.config.pop("GOOGLE_TOKEN_VERIFIER", None)
    response = client.post("/api/v1/auth/google", json={"id_token": "unused"})
    assert response.status_code == 400


def test_google_login_with_verified_claims(app, client):
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "test-client",
        "exp": int(time.time()) + 600,
        "email": "learner@example.com",
        "email_verified": True,
        "sub": "google-subject-123",
        "picture": "https://example.com/p.png",
    }
    app.config["GOOGLE_TOKEN_VERIFIER"] = lambda token: claims

    response = client.post("/api/v1/auth/google", json={"id_token": "verified"})
    assert response.status_code == 200
    body = response.get_json()
    assert body["user"]["email"] == "learner@example.com"
    assert body["tokens"]["access_token"]

    # Signing in again reuses the same account.
    again = client.post("/api/v1/auth/google", json={"id_token": "verified"})
    assert again.status_code == 200
    assert again.get_json()["user"]["id"] == body["user"]["id"]

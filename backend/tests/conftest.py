"""Shared pytest fixtures.

Each test gets a fresh application and a fresh in-memory database so tests are
isolated and can run in any order.
"""

from __future__ import annotations

import pytest

from app import create_app
from app.extensions import db as _db


@pytest.fixture()
def app(tmp_path):
    application = create_app("testing")
    application.config.update(
        UPLOAD_DIR=str(tmp_path / "uploads"),
        MODEL_CATALOG_PATH=str(tmp_path / "catalog.json"),
    )
    with application.app_context():
        _db.create_all()
        yield application
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register_user(client, username="alice", email=None, password="Password123"):
    return client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": email or f"{username}@example.com",
            "password": password,
        },
    )


@pytest.fixture()
def make_user(client):
    def _make(username="alice", email=None, password="Password123"):
        response = register_user(client, username=username, email=email, password=password)
        assert response.status_code == 201, response.get_json()
        data = response.get_json()
        return {
            "id": data["user"]["id"],
            "user": data["user"],
            "tokens": data["tokens"],
            "headers": {"Authorization": f"Bearer {data['tokens']['access_token']}"},
        }

    return _make


@pytest.fixture()
def auth(make_user):
    return make_user()

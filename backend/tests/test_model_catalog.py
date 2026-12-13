"""Model catalog validation and filtering tests."""

from __future__ import annotations

import json
from pathlib import Path


def _entry(**overrides):
    entry = {
        "id": "tutor-small-q4",
        "name": "Mirai-Q Tutor Small",
        "format": "gguf",
        "runtime": "llama.cpp",
        "hf_repo": "example/tutor-small",
        "revision": "a" * 40,
        "filename": "tutor-small-q4_k_m.gguf",
        "size_bytes": 950000000,
        "sha256": "b" * 64,
        "license": "apache-2.0",
        "license_url": "https://huggingface.co/example/tutor-small",
        "chat_template_id": "tutor-v1",
        "recommended_context": 4096,
        "min_ram_bytes": 5000000000,
        "status": "approved",
        "internal_note": "do not expose",
    }
    entry.update(overrides)
    return entry


def _write_catalog(app, entries, version=2):
    path = Path(app.config["MODEL_CATALOG_PATH"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": version, "models": entries}))


def test_approved_entries_are_served_publicly(client, app):
    _write_catalog(app, [_entry()])

    response = client.get("/api/v1/models/catalog")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["catalog_version"] == 2
    assert payload["count"] == 1

    model = payload["models"][0]
    assert model["id"] == "tutor-small-q4"
    assert model["revision"] == "a" * 40
    assert model["resolve_url"] == (
        "https://huggingface.co/example/tutor-small/resolve/"
        f"{'a' * 40}/tutor-small-q4_k_m.gguf"
    )
    assert "internal_note" not in model


def test_unapproved_and_unsafe_entries_are_never_served(client, app):
    _write_catalog(
        app,
        [
            _entry(),
            _entry(id="draft", status="draft"),
            _entry(id="bad-sha", sha256="short"),
            _entry(id="mutable-revision", revision="main"),
            _entry(id="traversal", filename="../../evil.gguf"),
            _entry(id="http-license", license_url="http://example.com/license"),
            _entry(id="bad-size", size_bytes=0),
            _entry(id="bad-format", format="safetensors"),
        ],
    )

    payload = client.get("/api/v1/models/catalog").get_json()
    assert [model["id"] for model in payload["models"]] == ["tutor-small-q4"]


def test_catalog_search_and_format_filter(client, app):
    _write_catalog(
        app,
        [
            _entry(id="alpha", name="Algebra Tutor"),
            _entry(
                id="beta",
                name="Physics Tutor",
                hf_repo="example/physics",
                filename="physics.gguf",
            ),
        ],
    )

    search = client.get("/api/v1/models/catalog?q=physics").get_json()
    assert [model["id"] for model in search["models"]] == ["beta"]

    other_format = client.get("/api/v1/models/catalog?format=safetensors").get_json()
    assert other_format["models"] == []
    assert other_format["count"] == 0


def test_missing_or_malformed_catalog_fails_closed(client, app):
    Path(app.config["MODEL_CATALOG_PATH"]).write_text("{not json")
    response = client.get("/api/v1/models/catalog")
    assert response.status_code == 200
    assert response.get_json()["models"] == []

    Path(app.config["MODEL_CATALOG_PATH"]).unlink()
    response = client.get("/api/v1/models/catalog")
    assert response.status_code == 200
    assert response.get_json()["models"] == []

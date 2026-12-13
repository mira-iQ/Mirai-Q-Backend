"""Trusted, allowlisted GGUF model catalog.

The catalog is a local JSON file maintained by operators after verifying model
provenance, license and checksum. This service fails closed: entries with a
missing checksum, a mutable revision, an unsafe filename or a non-HTTPS URL are
never served. The API never downloads or proxies model weights.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from urllib.parse import quote, urlparse

from flask import current_app

logger = logging.getLogger(__name__)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^[0-9a-f]{7,64}$")
_HF_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$")
_FILENAME = re.compile(r"^[^/\\]+\.gguf$")
_MODEL_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")

_REQUIRED_FIELDS = (
    "id",
    "name",
    "hf_repo",
    "revision",
    "filename",
    "size_bytes",
    "sha256",
    "license",
    "license_url",
    "chat_template_id",
    "recommended_context",
    "min_ram_bytes",
    "status",
)

_OUTPUT_FIELDS = (
    "id",
    "name",
    "format",
    "runtime",
    "hf_repo",
    "revision",
    "filename",
    "size_bytes",
    "sha256",
    "license",
    "license_url",
    "chat_template_id",
    "recommended_context",
    "min_ram_bytes",
    "status",
    "model_card_url",
    "languages",
    "limitations",
    "notes",
)


def _is_int(value, *, minimum: int, maximum: int | None = None) -> bool:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        return False
    return maximum is None or value <= maximum


def _is_https(value) -> bool:
    if not isinstance(value, str) or len(value) > 500:
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _valid_entry(entry) -> dict | None:
    if not isinstance(entry, dict):
        return None
    for field in _REQUIRED_FIELDS:
        if entry.get(field) in (None, ""):
            return None

    model_id = str(entry["id"])
    repository = str(entry["hf_repo"])
    revision = str(entry["revision"]).lower()
    filename = str(entry["filename"])

    if entry["status"] != "approved":
        return None
    if not _MODEL_ID.fullmatch(model_id):
        return None
    if entry.get("format", "gguf") != "gguf":
        return None
    if entry.get("runtime", "llama.cpp") != "llama.cpp":
        return None
    if not _HF_REPO.fullmatch(repository):
        return None
    if not _REVISION.fullmatch(revision):
        return None
    if not _FILENAME.fullmatch(filename):
        return None
    if not _SHA256.fullmatch(str(entry["sha256"]).lower()):
        return None
    if not _is_int(entry["size_bytes"], minimum=1):
        return None
    if not _is_int(
        entry["recommended_context"], minimum=512, maximum=1_048_576
    ):
        return None
    if not _is_int(entry["min_ram_bytes"], minimum=1):
        return None
    if not _is_https(entry["license_url"]):
        return None
    if entry.get("model_card_url") is not None and not _is_https(
        entry["model_card_url"]
    ):
        return None

    normalized = dict(entry)
    normalized["revision"] = revision
    return normalized


def _serialize(entry: dict) -> dict:
    data = {field: entry.get(field) for field in _OUTPUT_FIELDS}
    data["format"] = entry.get("format", "gguf")
    data["runtime"] = entry.get("runtime", "llama.cpp")
    data["languages"] = list(entry.get("languages") or [])
    data["limitations"] = list(entry.get("limitations") or [])
    data["resolve_url"] = (
        f"https://huggingface.co/{entry['hf_repo']}/resolve/"
        f"{entry['revision']}/{quote(entry['filename'])}"
    )
    return data


def _load() -> tuple[int, list[dict]]:
    path = Path(current_app.config["MODEL_CATALOG_PATH"])
    if not path.is_file():
        return 1, []

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("model catalog could not be parsed")
        return 1, []

    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        logger.warning("model catalog has an invalid shape")
        return 1, []

    version = payload.get("version", 1)
    if not isinstance(version, int) or isinstance(version, bool):
        version = 1

    entries = []
    for raw in payload["models"]:
        entry = _valid_entry(raw)
        if entry is None:
            logger.warning("ignoring an invalid or unapproved model catalog entry")
            continue
        entries.append(entry)
    return version, entries


def list_models(
    query: str | None = None, model_format: str | None = None
) -> tuple[list[dict], int]:
    version, entries = _load()

    if model_format is not None and model_format != "gguf":
        return [], version

    if query:
        needle = str(query).strip().lower()
        entries = [
            entry
            for entry in entries
            if needle
            in " ".join(
                str(entry.get(field, ""))
                for field in ("id", "name", "hf_repo", "license")
            ).lower()
        ]

    entries.sort(key=lambda entry: (entry["name"].lower(), entry["id"]))
    return [_serialize(entry) for entry in entries], version

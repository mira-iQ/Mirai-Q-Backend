"""Space resource upload, listing and download.

Uploads are streamed to a temporary file and atomically moved into place so a
failed upload never leaves a partial usable object. Only an allowlist of
educational file types is accepted, storage keys are server-generated, and the
original filename is never used as a path. File writes happen before the
database row is committed; a failed commit removes the stored object.
"""

from __future__ import annotations

import hashlib
import mimetypes
import os
import uuid
from pathlib import Path

from flask import current_app
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from ..errors import (
    Conflict,
    Forbidden,
    NotFound,
    PayloadTooLarge,
    UnsupportedMediaType,
    ValidationFailed,
)
from ..extensions import db
from ..models import Resource, User, bump_version, utcnow
from ..models.constants import CHANGE_CREATE, CHANGE_DELETE
from ..policies import can_manage_members, can_upload_resource
from ..repositories import ResourceRepository
from ..schemas.resource import resource_schema
from ..utils.pagination import paginate
from .change_log_service import record_space_change
from .space_service import get_member_space

ALLOWED_EXTENSIONS = frozenset(
    {
        "csv",
        "doc",
        "docx",
        "gif",
        "jpeg",
        "jpg",
        "json",
        "md",
        "markdown",
        "mp3",
        "mp4",
        "pdf",
        "png",
        "ppt",
        "pptx",
        "txt",
        "wav",
        "webp",
        "xls",
        "xlsx",
        "zip",
    }
)

_CHUNK_SIZE = 1024 * 1024


def _safe_filename(raw: str) -> tuple[str, str]:
    filename = secure_filename(raw or "").strip("._")
    if not filename:
        filename = "resource"
    filename = filename[:255]
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaType("This file type is not supported")
    return filename, extension


def serialize_resource(resource: Resource) -> dict:
    data = resource_schema.dump(resource)
    data["download_url"] = (
        f"/api/v1/spaces/{resource.space_id}/resources/{resource.id}/download"
    )
    return data


def list_resources(user: User, space_id: uuid.UUID, page: int, per_page: int):
    space = get_member_space(user, space_id)
    return paginate(ResourceRepository.for_space(space.id), page, per_page)


def upload_resource(user: User, space_id: uuid.UUID, file_storage) -> Resource:
    space = get_member_space(user, space_id)
    if not can_upload_resource(user, space):
        raise Forbidden("You cannot upload resources to this Space")

    if file_storage is None or not file_storage.filename:
        raise ValidationFailed("A file is required")

    filename, extension = _safe_filename(file_storage.filename)
    mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    max_bytes = int(current_app.config["RESOURCE_MAX_BYTES"])

    upload_dir = Path(current_app.config["UPLOAD_DIR"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    object_key = f"{uuid.uuid4().hex}.{extension}"
    destination = upload_dir / object_key
    partial = upload_dir / f".{object_key}.part"

    digest = hashlib.sha256()
    size = 0
    try:
        with open(partial, "wb") as output:
            while True:
                chunk = file_storage.stream.read(_CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise PayloadTooLarge(
                        f"Files must be {max_bytes // (1024 * 1024)} MB or smaller"
                    )
                digest.update(chunk)
                output.write(chunk)
        if size == 0:
            raise ValidationFailed("The uploaded file is empty")
        os.replace(partial, destination)
    except BaseException:
        partial.unlink(missing_ok=True)
        destination.unlink(missing_ok=True)
        raise

    resource = Resource(
        space_id=space.id,
        uploader_id=user.id,
        filename=filename,
        object_key=object_key,
        checksum=digest.hexdigest(),
        mime_type=mime_type,
        size_bytes=size,
    )
    db.session.add(resource)
    try:
        db.session.flush()
        record_space_change(
            space.id,
            entity_type="resource",
            entity_id=resource.id,
            operation=CHANGE_CREATE,
            version=resource.version,
            actor_id=user.id,
            payload=resource_schema.dump(resource),
        )
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        destination.unlink(missing_ok=True)
        raise Conflict("Could not store the resource") from exc
    return resource


def get_resource_for_download(
    user: User, space_id: uuid.UUID, resource_id: uuid.UUID
) -> tuple[Resource, Path]:
    space = get_member_space(user, space_id)
    resource = ResourceRepository.get_active(resource_id, space.id)
    if resource is None:
        raise NotFound("Resource not found")

    path = Path(current_app.config["UPLOAD_DIR"]) / resource.object_key
    if not path.is_file():
        raise NotFound("Resource file is unavailable")
    return resource, path


def delete_resource(
    user: User, space_id: uuid.UUID, resource_id: uuid.UUID
) -> None:
    space = get_member_space(user, space_id)
    resource = ResourceRepository.get_active(resource_id, space.id)
    if resource is None:
        raise NotFound("Resource not found")
    if resource.uploader_id != user.id and not can_manage_members(user, space):
        raise Forbidden("You cannot delete this resource")

    resource.deleted_at = utcnow()
    bump_version(resource)
    db.session.flush()
    record_space_change(
        space.id,
        entity_type="resource",
        entity_id=resource.id,
        operation=CHANGE_DELETE,
        version=resource.version,
        actor_id=user.id,
        payload={"id": str(resource.id), "deleted": True},
    )
    db.session.commit()

"""Space resource routes."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import current_user, jwt_required

from ....extensions import limiter
from ....services import resource_service
from ....utils.pagination import parse_pagination

bp = Blueprint("resources", __name__)


@bp.get("/spaces/<uuid:space_id>/resources")
@jwt_required()
def list_resources(space_id: uuid.UUID):
    page, per_page = parse_pagination()
    items, meta = resource_service.list_resources(current_user, space_id, page, per_page)
    return jsonify(
        {
            "resources": [resource_service.serialize_resource(item) for item in items],
            "meta": meta,
        }
    )


@bp.post("/spaces/<uuid:space_id>/resources")
@jwt_required()
@limiter.limit("30 per hour")
def upload_resource(space_id: uuid.UUID):
    resource = resource_service.upload_resource(
        current_user, space_id, request.files.get("file")
    )
    return (
        jsonify({"resource": resource_service.serialize_resource(resource)}),
        201,
    )


@bp.get("/spaces/<uuid:space_id>/resources/<uuid:resource_id>/download")
@jwt_required()
def download_resource(space_id: uuid.UUID, resource_id: uuid.UUID):
    resource, path = resource_service.get_resource_for_download(
        current_user, space_id, resource_id
    )
    response = send_file(
        path,
        mimetype=resource.mime_type,
        as_attachment=True,
        download_name=resource.filename,
        max_age=0,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.delete("/spaces/<uuid:space_id>/resources/<uuid:resource_id>")
@jwt_required()
def delete_resource(space_id: uuid.UUID, resource_id: uuid.UUID):
    resource_service.delete_resource(current_user, space_id, resource_id)
    return jsonify({"message": "Resource deleted"})

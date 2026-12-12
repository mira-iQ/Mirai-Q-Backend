"""API error taxonomy and JSON error handlers.

Routes and services raise :class:`ApiError` subclasses instead of building
responses. Handlers translate them into a consistent JSON envelope and avoid
leaking internal details (stack traces, SQL, secrets) to clients.
"""

from __future__ import annotations

from flask import Flask, current_app, jsonify, request
from marshmallow import ValidationError as MarshmallowValidationError
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    """Base class for expected, client-safe API failures."""

    status_code = 400
    code = "bad_request"

    def __init__(
        self,
        message: str = "Request could not be processed",
        *,
        status_code: int | None = None,
        code: str | None = None,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.details = details or {}

    def to_dict(self) -> dict:
        payload = {"code": self.code, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return {"error": payload}


class BadRequest(ApiError):
    status_code = 400
    code = "bad_request"


class AuthenticationRequired(ApiError):
    status_code = 401
    code = "authentication_required"


class Forbidden(ApiError):
    status_code = 403
    code = "forbidden"


class NotFound(ApiError):
    status_code = 404
    code = "not_found"


class Conflict(ApiError):
    status_code = 409
    code = "conflict"


class ValidationFailed(ApiError):
    status_code = 422
    code = "validation_failed"


class PayloadTooLarge(ApiError):
    status_code = 413
    code = "payload_too_large"


class UnsupportedMediaType(ApiError):
    status_code = 415
    code = "unsupported_media_type"


class RateLimited(ApiError):
    status_code = 429
    code = "rate_limited"


def _json_error(status: int, code: str, message: str, details: dict | None = None):
    payload = {"error": {"code": code, "message": message}}
    if details:
        payload["error"]["details"] = details
    return jsonify(payload), status


def register_error_handlers(app: Flask) -> None:
    """Register JSON error handlers on the application."""

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        return jsonify(error.to_dict()), error.status_code

    @app.errorhandler(MarshmallowValidationError)
    def handle_validation_error(error: MarshmallowValidationError):
        return _json_error(422, "validation_failed", "Invalid request payload", error.messages)

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(error: IntegrityError):
        app.logger.warning("database integrity error on %s", request.path)
        return _json_error(409, "conflict", "The request conflicts with existing data")

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException):
        code = (error.name or "http_error").lower().replace(" ", "_")
        return _json_error(error.code or 500, code, error.description or "Request failed")

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        app.logger.exception("unhandled error on %s", request.path)
        if current_app.config.get("TESTING"):
            raise error
        return _json_error(500, "internal_error", "An unexpected error occurred")

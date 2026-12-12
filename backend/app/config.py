"""Application configuration.

Configuration is environment driven so the same image can run in development,
CI and production. Development defaults favour running fully offline with a
local SQLite database; production requires explicit secrets and a real
database URL.
"""

from __future__ import annotations

import os
from datetime import timedelta

try:  # pragma: no cover - dotenv is optional outside development
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass

BACKEND_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
APP_DIR = os.path.join(BACKEND_DIR, "app")


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _list(value: str | None, default: list[str] | None = None) -> list[str]:
    if not value:
        return list(default or [])
    return [item.strip() for item in value.split(",") if item.strip()]


class Config:
    """Shared configuration defaults."""

    ENV = "base"
    DEBUG = False
    TESTING = False

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-secret-change-me")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or SECRET_KEY
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=_int(os.getenv("JWT_ACCESS_MINUTES"), 15))
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=_int(os.getenv("JWT_REFRESH_DAYS"), 30))
    JWT_TOKEN_LOCATION = ["headers"]
    JWT_HEADER_TYPE = "Bearer"
    JWT_ERROR_MESSAGE_KEY = "message"

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///miraiq.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS: dict = {"pool_pre_ping": True}

    CORS_ORIGINS = _list(os.getenv("CORS_ORIGINS"), ["http://localhost:5173"])
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_ENABLED = _bool(os.getenv("RATELIMIT_ENABLED"), True)
    RATELIMIT_DEFAULT = []

    MAX_CONTENT_LENGTH = _int(os.getenv("MAX_CONTENT_LENGTH"), 32 * 1024 * 1024)

    UPLOAD_DIR = os.getenv("UPLOAD_DIR", os.path.join(BACKEND_DIR, "uploads"))
    RESOURCE_MAX_BYTES = _int(os.getenv("RESOURCE_MAX_BYTES"), 25 * 1024 * 1024)

    SYNC_MAX_BATCH_OPERATIONS = _int(os.getenv("SYNC_MAX_BATCH_OPERATIONS"), 100)
    SYNC_MAX_PAYLOAD_BYTES = _int(os.getenv("SYNC_MAX_PAYLOAD_BYTES"), 256 * 1024)

    INVITE_TOKEN_TTL_SECONDS = _int(os.getenv("INVITE_TOKEN_TTL_SECONDS"), 7 * 24 * 3600)

    MODEL_CATALOG_PATH = os.getenv(
        "MODEL_CATALOG_PATH", os.path.join(BACKEND_DIR, "model-catalog", "catalog.json")
    )

    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
    GOOGLE_ISSUER = os.getenv("GOOGLE_ISSUER", "https://accounts.google.com")

    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL") or REDIS_URL
    CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND") or REDIS_URL


class DevelopmentConfig(Config):
    ENV = "development"
    DEBUG = _bool(os.getenv("DEBUG"), True)


class TestingConfig(Config):
    ENV = "testing"
    TESTING = True
    DEBUG = False

    SECRET_KEY = "testing-secret-key-not-for-production-0123456789"
    JWT_SECRET_KEY = "testing-jwt-secret-key-not-for-production-0123456789"
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "sqlite://")
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "connect_args": {"check_same_thread": False},
    }
    RATELIMIT_ENABLED = False
    CORS_ORIGINS = ["http://testserver"]
    UPLOAD_DIR = os.getenv("TEST_UPLOAD_DIR", os.path.join(BACKEND_DIR, "instance", "test-uploads"))
    INVITE_TOKEN_TTL_SECONDS = 3600
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=1)


class ProductionConfig(Config):
    ENV = "production"
    DEBUG = False
    RATELIMIT_ENABLED = True


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "base": Config,
}


def get_config(name: str | None = None):
    """Return a configuration class for a name or environment variable."""
    key = (name or os.getenv("FLASK_ENV") or "development").strip().lower()
    return CONFIG_MAP.get(key, DevelopmentConfig)

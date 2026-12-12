"""Custom Flask CLI commands for local development and operations."""

from __future__ import annotations

import click
from flask import Flask

from .extensions import db


def register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db() -> None:
        """Create all tables (development shortcut; use migrations in prod)."""
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("info")
    def info() -> None:
        """Print non-sensitive runtime configuration."""
        uri = app.config["SQLALCHEMY_DATABASE_URI"]
        safe_uri = uri.split("@")[-1] if "@" in uri else uri
        click.echo(f"env={app.config['ENV']} debug={app.config['DEBUG']} db={safe_uri}")

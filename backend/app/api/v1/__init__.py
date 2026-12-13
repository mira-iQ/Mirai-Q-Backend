"""Version 1 of the Mirai-Q REST API.

Blueprints are registered on a freshly created parent blueprint for every
application instance so multiple apps can coexist in tests without duplicate
registration errors.
"""

from __future__ import annotations

from flask import Blueprint, Flask


def register_blueprints(app: Flask) -> None:
    api_v1 = Blueprint("api_v1", __name__, url_prefix="/api/v1")

    from .assignments import bp as assignments_bp
    from .auth import bp as auth_bp
    from .health import bp as health_bp
    from .join_requests import bp as join_requests_bp
    from .memberships import bp as memberships_bp
    from .models import bp as models_bp
    from .notifications import bp as notifications_bp
    from .resources import bp as resources_bp
    from .shared_runs import bp as shared_runs_bp
    from .spaces import bp as spaces_bp
    from .study_sessions import bp as study_sessions_bp
    from .sync import bp as sync_bp
    from .users import bp as users_bp

    api_v1.register_blueprint(health_bp, url_prefix="/health")
    api_v1.register_blueprint(auth_bp, url_prefix="/auth")
    api_v1.register_blueprint(users_bp)
    api_v1.register_blueprint(spaces_bp)
    api_v1.register_blueprint(join_requests_bp)
    api_v1.register_blueprint(memberships_bp)
    api_v1.register_blueprint(models_bp)
    api_v1.register_blueprint(notifications_bp)
    api_v1.register_blueprint(resources_bp)
    api_v1.register_blueprint(assignments_bp)
    api_v1.register_blueprint(study_sessions_bp)
    api_v1.register_blueprint(shared_runs_bp)
    api_v1.register_blueprint(sync_bp)

    app.register_blueprint(api_v1)

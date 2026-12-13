"""TASKORA application factory."""

import importlib.abc
import importlib.util
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, request, url_for
from flask_wtf.csrf import CSRFError


class _PurePythonSQLAlchemyFinder(importlib.abc.MetaPathFinder):
    """Load SQLAlchemy's bundled pure-Python *_cy.py modules if .pyd extensions are blocked."""

    def __init__(self, sqlalchemy_root: Path) -> None:
        self.sqlalchemy_root = sqlalchemy_root

    def find_spec(self, fullname, path, target=None):
        if not fullname.startswith("sqlalchemy.") or not fullname.endswith("_cy"):
            return None
        rel_parts = fullname.split(".")[1:]
        py_file = self.sqlalchemy_root.joinpath(*rel_parts).with_suffix(".py")
        if py_file.is_file():
            return importlib.util.spec_from_file_location(fullname, py_file)
        return None


def _ensure_sqlalchemy_importable() -> None:
    """Fall back to SQLAlchemy's pure-Python modules if native .pyd extensions fail to load."""
    try:
        import sqlalchemy  # noqa: F401
    except ImportError:
        for mod_name in [m for m in sys.modules if m == "sqlalchemy" or m.startswith("sqlalchemy.")]:
            del sys.modules[mod_name]

        spec = importlib.util.find_spec("sqlalchemy")
        if spec and spec.origin:
            sqlalchemy_root = Path(spec.origin).resolve().parent
            sys.meta_path.insert(0, _PurePythonSQLAlchemyFinder(sqlalchemy_root))
            import sqlalchemy  # noqa: F401


_ensure_sqlalchemy_importable()

from sqlalchemy import event  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.config import CONFIG_MAP, DevelopmentConfig  # noqa: E402
from app.extensions import csrf, db, login_manager  # noqa: E402


def create_app(config_name=None, test_config=None):
    """Create and configure the Flask application instance."""
    load_dotenv()

    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)

    env_name = (config_name or os.environ.get("FLASK_ENV") or "development").lower()
    config_class = CONFIG_MAP.get(env_name, DevelopmentConfig)
    app.config.from_object(config_class)

    if test_config is not None:
        app.config.from_mapping(test_config)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is not configured. Set SECRET_KEY in your environment or .env file."
        )

    _register_extensions(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_context_processors(app)

    with app.app_context():
        db.create_all()
        _run_safe_sqlite_migrations()

    return app


def _run_safe_sqlite_migrations():
    """Add new columns to existing SQLite tables without touching user data."""
    from sqlalchemy import text

    if not str(db.engine.url).startswith("sqlite"):
        return
    with db.engine.connect() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(tasks)")).fetchall()}
        migrations = {
            "actual_minutes": "ALTER TABLE tasks ADD COLUMN actual_minutes INTEGER",
            "recurrence": "ALTER TABLE tasks ADD COLUMN recurrence VARCHAR(20) NOT NULL DEFAULT ''",
            "is_archived": "ALTER TABLE tasks ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT 0",
            "task_type": "ALTER TABLE tasks ADD COLUMN task_type VARCHAR(30) NOT NULL DEFAULT 'general'",
            "exam_time": "ALTER TABLE tasks ADD COLUMN exam_time VARCHAR(20) NOT NULL DEFAULT ''",
            "exam_type": "ALTER TABLE tasks ADD COLUMN exam_type VARCHAR(30) NOT NULL DEFAULT ''",
            "exam_location": "ALTER TABLE tasks ADD COLUMN exam_location VARCHAR(160) NOT NULL DEFAULT ''",
            "syllabus": "ALTER TABLE tasks ADD COLUMN syllabus TEXT NOT NULL DEFAULT ''",
            "topic": "ALTER TABLE tasks ADD COLUMN topic VARCHAR(160) NOT NULL DEFAULT ''",
            "study_goal": "ALTER TABLE tasks ADD COLUMN study_goal VARCHAR(255) NOT NULL DEFAULT ''",
            "notes": "ALTER TABLE tasks ADD COLUMN notes TEXT NOT NULL DEFAULT ''",
        }
        for col, ddl in migrations.items():
            if col not in cols:
                conn.execute(text(ddl))
        conn.commit()


def _register_context_processors(app):
    """Inject user theme and settings into all templates."""
    from flask_login import current_user
    from app.models.settings import get_or_create_user_settings

    @app.context_processor
    def inject_user_preferences():
        if current_user.is_authenticated:
            settings = get_or_create_user_settings(current_user.id)
            return {
                "user_settings": settings,
                "user_theme": settings.theme,
            }
        return {
            "user_settings": None,
            "user_theme": "system",
        }


def _enable_sqlite_foreign_keys():
    """Ensure SQLite enforces foreign key constraints on every connection."""
    @event.listens_for(Engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        if type(dbapi_connection).__module__.startswith("sqlite3"):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()


def _register_extensions(app):
    """Bind Flask extensions and configure user loading."""
    _enable_sqlite_foreign_keys()
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    from app.models import User

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    @login_manager.unauthorized_handler
    def handle_unauthorized():
        if request.path.startswith("/api/"):
            return jsonify({"error": "Authentication required."}), 401
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))


def _register_blueprints(app):
    """Register modular application blueprints."""
    from app.api import api_bp
    from app.auth import auth_bp
    from app.main import main_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)


def _register_error_handlers(app):
    """Return JSON errors for API routes on CSRF failures."""
    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Security token expired or missing. Refresh the page and try again."}), 400
        return error.description, 400

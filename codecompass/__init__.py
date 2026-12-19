import os
import re
from pathlib import Path

from flask import Flask
from werkzeug.routing import IntegerConverter

from . import auth, catalog, db, demo, pwa, static_files, views


class RowIdConverter(IntegerConverter):
    """A whole number in an address, as `<int:...>`. One too large for a database id matches no
    page, so it is not found like any other missing row."""

    def __init__(self, url_map):
        super().__init__(url_map, max=2**63 - 1)


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.url_map.converters["int"] = RowIdConverter
    if os.environ.get("CODECOMPASS_MODE", "local") != "hosted":
        # Local mode keeps its database here. A hosted server's files may be read-only.
        Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    # The demo (R-25) uses its own database, so it never touches real data.
    app.config["DEMO"] = os.environ.get("CODECOMPASS_DEMO") == "1"
    default_db = "demo.sqlite" if app.config["DEMO"] else "codecompass.sqlite"
    app.config["DATABASE"] = os.environ.get(
        "CODECOMPASS_DATABASE",
        str(Path(app.instance_path) / default_db),
    )
    # Local mode (the default) keeps one user's data in the SQLite file above. Hosted mode
    # (R-50) keeps each account's data in PostgreSQL at CODECOMPASS_DATABASE_URL.
    app.config["MODE"] = os.environ.get("CODECOMPASS_MODE", "local")
    app.config["DATABASE_URL"] = os.environ.get("CODECOMPASS_DATABASE_URL")
    # Signs the session cookie. Hosted mode needs a fixed secret, so sign-ins survive restarts.
    app.config["SECRET_KEY"] = os.environ.get("CODECOMPASS_SECRET_KEY") or os.urandom(16).hex()
    # Hosted mode's GitHub and Google sign-in (R-51): the OAuth clients registered for this
    # site. Each sign-in button shows only when its client ID is set.
    app.config["GITHUB_CLIENT_ID"] = os.environ.get("CODECOMPASS_GITHUB_CLIENT_ID")
    app.config["GITHUB_CLIENT_SECRET"] = os.environ.get("CODECOMPASS_GITHUB_CLIENT_SECRET")
    app.config["GOOGLE_CLIENT_ID"] = os.environ.get("CODECOMPASS_GOOGLE_CLIENT_ID")
    app.config["GOOGLE_CLIENT_SECRET"] = os.environ.get("CODECOMPASS_GOOGLE_CLIENT_SECRET")
    # Hosted mode's account cap (R-51), when set: otherwise MAX_ACCOUNTS in core/constants.py.
    # It can be raised without changing the code; 0 closes sign-up.
    max_accounts = os.environ.get("CODECOMPASS_MAX_ACCOUNTS", "").strip()
    if max_accounts:
        if not re.fullmatch(r"[0-9]+", max_accounts):
            raise RuntimeError("CODECOMPASS_MAX_ACCOUNTS must be a whole number, 0 or more.")
        app.config["MAX_ACCOUNTS"] = int(max_accounts)
    app.config["PATTERNS_PATH"] = str(catalog.DATA_DIR / "patterns.csv")
    # Largest accepted upload, for CSV import (R-19).
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
    app.config["CATALOG_PATH"] = str(catalog.DATA_DIR / "catalog.csv")
    # The curated guides for each pattern (R-59), built from docs/resources.md.
    app.config["RESOURCES_PATH"] = str(catalog.DATA_DIR / "resources.csv")
    # The company presets for interviews (R-60), built by the build-companies command.
    app.config["COMPANIES_PATH"] = str(catalog.DATA_DIR / "companies.csv")
    # The unreviewed Codeforces reserve (R-37).
    reserve = catalog.DATA_DIR / "reserve.csv"
    app.config["RESERVE_PATH"] = str(reserve) if reserve.exists() else None
    # Codeforces and AtCoder problems the reserve cannot hold, read only to fill in the custom-problem form.
    unmapped = catalog.DATA_DIR / "reserve_unmapped.csv"
    app.config["UNMAPPED_PATH"] = str(unmapped) if unmapped.exists() else None
    # Local mode answers only this machine's own host names (auth.py, core/validation.py). This
    # adds any extra name the app is reached by, such as one set in the system's hosts file.
    app.config["ALLOWED_HOSTS"] = frozenset(
        h.strip().lower() for h in os.environ.get("CODECOMPASS_ALLOWED_HOSTS", "").split(",") if h.strip())
    if test_config:
        app.config.update(test_config)

    if app.config["MODE"] == "hosted" and not app.testing and not os.environ.get("CODECOMPASS_SECRET_KEY"):
        raise RuntimeError("Hosted mode needs CODECOMPASS_SECRET_KEY, so sign-ins survive restarts.")
    db.init_app(app)
    catalog.init_app(app)
    demo.init_app(app)
    static_files.init_app(app)
    auth.init_app(app)
    app.register_blueprint(views.bp)
    app.register_blueprint(pwa.bp)
    return app

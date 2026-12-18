import hashlib
import re
from pathlib import Path

from codecompass import create_app
from codecompass.db import get_db

PACKAGE = Path(__file__).resolve().parent.parent / "codecompass"


def test_dashboard_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Dashboard" in response.data


def test_stylesheet_is_served_locally(client):
    assert b'href="/static/css/app.css?v=' in client.get("/").data
    response = client.get("/static/css/app.css")
    assert response.status_code == 200
    assert b"No framework" in response.data
    response.close()


def test_browsers_keep_static_files_until_they_change(client):
    """Each address carries a hash of the file, so one can be kept for a year (static_files.py)."""
    html = client.get("/").get_data(as_text=True)
    css = re.search(r'href="(/static/css/app\.css\?v=(\w+))"', html)
    version = hashlib.sha256((PACKAGE / "static" / "css" / "app.css").read_bytes()).hexdigest()[:10]
    assert css[2] == version
    kept = client.get(css[1])
    assert kept.headers["Cache-Control"] == "public, max-age=31536000, immutable"
    again = client.get(css[1], headers={"If-None-Match": kept.headers["ETag"]})
    assert again.status_code == 304 and "immutable" in again.headers["Cache-Control"]
    # Any other address for it is checked each time, so an old page never pins a new file.
    for path in ("/static/css/app.css", "/static/css/app.css?v=old"):
        response = client.get(path)
        assert response.status_code == 200 and "max-age=31536000" not in response.headers.get("Cache-Control", "")
        response.close()
    assert client.get("/static/css/none.css?v=1").status_code == 404
    kept.close()


def test_no_external_assets_in_templates():
    for template in (PACKAGE / "templates").rglob("*.html"):
        assert not re.search(r"(src|href)=[\"'](https?:)?//", template.read_text(encoding="utf-8")), template


def test_saved_data_survives_restart(app, db_path):
    with app.app_context():
        conn = get_db()
        conn.execute("INSERT INTO app_meta (key, value) VALUES ('probe', 'kept')")
        conn.commit()

    restarted = create_app({"TESTING": True, "DATABASE": db_path})
    with restarted.app_context():
        row = get_db().execute("SELECT value FROM app_meta WHERE key = 'probe'").fetchone()
    assert row["value"] == "kept"


def test_core_does_not_import_flask():
    for module in (PACKAGE / "core").rglob("*.py"):
        assert not re.search(r"^\s*(from|import)\s+flask\b", module.read_text(encoding="utf-8"), re.M), module


def test_buttons_update_without_reloading(client):
    html = client.get("/").get_data(as_text=True)
    assert 'src="/static/js/enhance.js?v=' in html
    assert 'data-swap="#today, #next-panel, #quant-panel, #security-panel, #messages"' in html
    response = client.get("/static/js/enhance.js")
    assert response.status_code == 200
    response.close()

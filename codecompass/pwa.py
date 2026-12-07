"""Installing CodeCompass on a phone or computer as a web app (R-63): its manifest, its service
worker, and the page the service worker shows with no connection.

All three are open without signing in, since the browser fetches them on its own, and none
holds anyone's data. The service worker keeps only the app's own static files and the offline
page, never a page with a user's data, which stays uncached as before (auth.py).
"""
from flask import Blueprint, current_app, jsonify, render_template, send_from_directory, url_for

bp = Blueprint("pwa", __name__)

# The navy of the header and the mark (app.css --band, favicon.svg).
THEME_COLOR = "#163d7a"
BACKGROUND = "#f6f7f9"  # The light theme's page colour (app.css --bg).


@bp.route("/manifest.webmanifest")
def manifest():
    icon = lambda name: url_for("static", filename=f"icons/{name}")  # noqa: E731
    response = jsonify({
        "id": "/",
        "name": "CodeCompass",
        "short_name": "CodeCompass",
        "description": "Track coding-interview practice by pattern.",
        "start_url": url_for("main.dashboard"),
        "scope": "/",
        "display": "standalone",
        "theme_color": THEME_COLOR,
        "background_color": BACKGROUND,
        "icons": [
            {"src": icon("icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": icon("icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": icon("maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    })
    response.mimetype = "application/manifest+json"
    return response


@bp.route("/service-worker.js")
def service_worker():
    """Served from the site's root, not /static/, so it can answer for every page. It is sent
    "no-cache" (in hosted mode "no-store", like every page, auth.py), so the browser checks for
    a new version on every visit."""
    return send_from_directory(current_app.static_folder, "js/service_worker.js", mimetype="text/javascript")


@bp.route("/offline")
def offline():
    return render_template("offline.html")

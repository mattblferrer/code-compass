"""Installing the app on a phone or computer (R-63)."""
import re
import struct
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "codecompass" / "static"


def png_size(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_the_manifest_names_the_app_and_its_icons(client):
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200 and response.mimetype == "application/manifest+json"
    manifest = response.get_json()
    assert manifest["name"] == "CodeCompass" and manifest["display"] == "standalone"
    assert manifest["start_url"] == "/" and manifest["scope"] == "/"
    sizes = {(icon["sizes"], icon["purpose"]) for icon in manifest["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= sizes
    for icon in manifest["icons"]:
        assert client.get(icon["src"]).status_code == 200
        width, height = png_size(STATIC / icon["src"].removeprefix("/static/").split("?")[0])
        assert f"{width}x{height}" == icon["sizes"]
    assert png_size(STATIC / "icons" / "apple-touch-icon.png") == (180, 180)


def test_every_page_links_the_manifest_and_registers_the_service_worker(client):
    html = client.get("/").get_data(as_text=True)
    assert '<link rel="manifest" href="/manifest.webmanifest">' in html
    assert 'src="/static/js/install.js?v=' in html and "apple-touch-icon.png" in html
    assert 'register("/service-worker.js")' in (STATIC / "js" / "install.js").read_text(encoding="utf-8")


def test_the_service_worker_is_served_from_the_root_and_keeps_no_pages(client):
    response = client.get("/service-worker.js")
    assert response.status_code == 200 and response.mimetype == "text/javascript"
    assert response.headers["Cache-Control"] in ("no-cache", "no-store")  # no-store in hosted mode.
    source = response.get_data(as_text=True)
    kept = re.findall(r'"(/[^"]*)"', source.split("var KEEP = [", 1)[1].split("];", 1)[0])
    # Only the offline page and the app's own static files, each of which exists.
    assert kept[0] == "/offline" and all(path.startswith("/static/") for path in kept[1:])
    for path in kept:
        assert client.get(path).status_code == 200, path
    # Pages and other requests are fetched, never stored: only static files are put in the cache.
    assert source.count("cache.put(") == 1 and 'url.pathname.indexOf("/static/") === 0' in source
    # Kept by path alone, so a new version of a file takes the old one's place.
    assert "cache.put(url.pathname, copy)" in source and "caches.match(url.pathname)" in source


def test_the_offline_page_stands_alone(client):
    html = client.get("/offline").get_data(as_text=True)
    assert "reach CodeCompass" in html and 'href="/"' in html
    # It is kept by the service worker, so it shows no account, navigation, or other page's parts.
    assert 'class="tab-bar"' not in html and "Reviews</a>" not in html and "install.js" not in html

"""Static files that browsers can keep.

Each address from `url_for("static", ...)` carries a short hash of the file's contents, such as
/static/css/app.css?v=3f2a9c1b7d. A changed file therefore has a new address, so a browser may
keep one for a year without asking again, and never shows an old style or script after an
update. An address without the current hash is still served, and checked each time as before.
"""
import hashlib
import os

from flask import request
from werkzeug.utils import safe_join

KEEP = "public, max-age=31536000, immutable"


def init_app(app):
    known = {}  # {filename: ((modified, size), hash)}, so a file is read again only once it changes.

    def version(filename):
        """The first characters of the file's hash, or None if there is no such file."""
        path = safe_join(app.static_folder, filename or "")
        try:
            info = os.stat(path)
            stamp = (info.st_mtime_ns, info.st_size)
            if known.get(filename, (None,))[0] != stamp:
                with open(path, "rb") as f:
                    known[filename] = (stamp, hashlib.sha256(f.read()).hexdigest()[:10])
        except (OSError, TypeError):  # No such file, or a name that leads outside the folder.
            return None
        return known[filename][1]

    @app.url_defaults
    def add_version(endpoint, values):
        if endpoint == "static" and "v" not in values:
            found = version(values.get("filename"))
            if found:
                values["v"] = found

    @app.after_request
    def keep_versioned(response):
        if (request.endpoint == "static" and response.status_code in (200, 304) and "v" in request.args
                and request.args["v"] == version(request.view_args["filename"])):
            response.headers["Cache-Control"] = KEEP
        return response

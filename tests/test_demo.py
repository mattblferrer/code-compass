"""Demo dataset (R-25)."""
from datetime import date

import pytest

from codecompass import create_app, demo
from conftest import app_db


@pytest.fixture
def demo_app(tmp_path):
    return create_app({
        "TESTING": True,
        "DEMO": True,
        "DATABASE": str(tmp_path / "demo.sqlite"),
        "RESERVE_PATH": None,
    })


def build(app):
    conn = app_db(app)
    try:
        demo.build(conn, date.today().isoformat())
        return [dict(r) for r in conn.execute("SELECT * FROM attempts ORDER BY id")]
    finally:
        conn.close()


def test_demo_covers_eight_weeks(demo_app):
    attempts = build(demo_app)
    first = date.fromisoformat(attempts[0]["date"])
    assert (date.today() - first).days >= 56
    assert any(a["review_of_problem_id"] for a in attempts)


def test_demo_is_repeatable(demo_app):
    first = build(demo_app)
    assert build(demo_app) == first


def test_demo_fills_the_dashboard(demo_app):
    build(demo_app)
    html = demo_app.test_client().get("/").get_data(as_text=True)
    assert "due" in html and "Review of" in html
    assert "No recommendations yet" not in html


def test_demo_has_a_few_weeks_of_security_practice(demo_app):
    attempts = build(demo_app)
    conn = app_db(demo_app)
    try:
        found = {}
        for r in conn.execute("""SELECT pp.problem_id, pt.category FROM problem_patterns pp
                                 JOIN patterns pt ON pt.id = pp.pattern_id"""):
            found.setdefault(r["problem_id"], set()).add(r["category"])
        kinds = {pid: ",".join(sorted(cats)) for pid, cats in found.items()}
        security_on = conn.execute("SELECT value FROM settings WHERE key = 'security_on'").fetchone()
    finally:
        conn.close()
    security = [a for a in attempts if kinds[a["problem_id"]] == "security"]
    assert 5 <= len(security) <= 12
    assert all((date.today() - date.fromisoformat(a["date"])).days <= demo.SECURITY_DAYS for a in security)
    # Every other attempt is on a problem with only core patterns, and the setting stays off.
    assert all(kinds[a["problem_id"]] in ("core", "security") for a in attempts)
    assert security_on is None or security_on["value"] == "0"


def test_adding_security_practice_leaves_the_coding_history_unchanged(demo_app, monkeypatch):
    def coding(attempts):
        return [(a["problem_id"], a["date"], a["outcome"], a["time_seconds"], a["notes"], a["review_of_problem_id"])
                for a in attempts]
    with_security = build(demo_app)
    monkeypatch.setattr(demo, "simulate_security", lambda *args: [])
    without = build(demo_app)
    security_ids = {a["problem_id"] for a in with_security} - {a["problem_id"] for a in without}
    assert security_ids
    assert coding(a for a in with_security if a["problem_id"] not in security_ids) == coding(without)


def test_demo_command_refuses_real_data(app):
    result = app.test_cli_runner().invoke(args=["demo"])
    assert result.exit_code != 0
    assert "CODECOMPASS_DEMO=1" in result.output

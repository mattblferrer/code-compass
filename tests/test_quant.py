"""Quant patterns: their switch, their own list and level, and older databases (R-62)."""
import csv
import os
import sqlite3
from datetime import date, timedelta

import pytest

from codecompass.core import constants as c
from codecompass.core.sites import FILTER_SITES, KINDS, is_hidden
from codecompass.db import get_db

ALL_SHOWN = {f"show:{site}:{kind}": "1" for site in FILTER_SITES for kind in KINDS}

QUANT_CATALOG = [
    ["Two Sum", "https://example.com/two-sum", "easy", "", "Test list", "Arrays and Hashing"],
    ["Valid Parentheses", "https://example.com/parens", "easy", "", "Test list", "Stack"],
    ["Daily Temperatures", "https://example.com/temps", "medium", "", "Test list", "Monotonic Stack and Queue; Stack"],
    ["Even Before Odd", "https://openquant.co/questions/even-before-odd", "easy", "", "OpenQuant", "Counting and Symmetry"],
    ["Odd Flips", "https://openquant.co/questions/odd-flips", "easy", "", "OpenQuant", "Counting and Symmetry"],
    ["Same Birthday", "https://openquant.co/questions/same-birthday", "easy", "", "OpenQuant", "Counting and Symmetry"],
    ["Race to Ace", "https://openquant.co/questions/race-to-ace", "medium", "", "OpenQuant",
     "Expected Value and Linearity; Counting and Symmetry"],
    ["Pirate Loot", "https://openquant.co/questions/pirate-loot", "easy", "", "OpenQuant", "Game Strategy"],
]
QUANT_TITLES = ("Even Before Odd", "Odd Flips", "Same Birthday", "Race to Ace", "Pirate Loot")


@pytest.fixture
def catalog_path(tmp_path):
    path = tmp_path / "catalog.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["title", "link", "difficulty", "rating", "source", "patterns"])
        writer.writerows(QUANT_CATALOG)
    return str(path)


def ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


def log(client, label, days_ago, outcome=c.SOLVED_ALONE):
    response = client.post("/log", data={"problem": label, "date": ago(days_ago), "outcome": outcome,
                                         "time_minutes": "", "time_seconds": "", "notes": ""})
    assert response.status_code == 302, response.get_data(as_text=True)


def save(client, **settings):
    form = {**ALL_SHOWN, "starting_difficulty": "easy", "reviews_on": "1", **settings}
    assert client.post("/settings", data=form).status_code == 302


def panels(client):
    """The dashboard's coding list and quant list (None when the quant list is not shown)."""
    html = client.get("/").get_data(as_text=True)
    coding = html.split('id="next-panel"', 1)[1].split("</section>", 1)[0]
    quant = html.split('id="quant-panel"', 1)[1].split("</section>", 1)[0] if 'id="quant-panel"' in html else None
    return html, coding, quant


def test_quant_is_off_by_default(client):
    html, coding, quant = panels(client)
    assert quant is None and "Quant level" not in html
    assert not any(title in coding for title in QUANT_TITLES)
    assert "Counting and Symmetry" not in html  # An inactive pattern with no attempts is not on the map.


def test_turning_quant_on_gives_it_a_list_of_its_own(client):
    save(client, quant_on="1")
    html, coding, quant = panels(client)
    assert quant is not None and "Quant level</dt><dd>Easy" in html
    assert any(title in quant for title in QUANT_TITLES)
    assert not any(title in quant for title in ("Two Sum", "Valid Parentheses", "Daily Temperatures"))
    assert not any(title in coding for title in QUANT_TITLES)
    assert "Counting and Symmetry" in html and "quant</span>" not in html.split('id="quant-panel"')[0]


def test_the_quant_level_comes_only_from_quant_attempts(client):
    save(client, quant_on="1")
    for label, days in (("Even Before Odd (OpenQuant)", 6), ("Odd Flips (OpenQuant)", 5),
                        ("Same Birthday (OpenQuant)", 4)):
        log(client, label, days)
    html, _, _ = panels(client)
    # Three easy quant problems solved alone move the quant level up a step (R-13); the
    # coding level, with no coding attempts, stays at the starting difficulty.
    assert "Quant level</dt><dd>Medium" in html
    assert "Current level</dt><dd>Easy" in html


def test_a_quant_target_shows_the_list_with_the_switch_off(client):
    save(client, **{"pref:Game Strategy": "target"})
    _, coding, quant = panels(client)
    assert quant is not None and "Pirate Loot" in quant
    assert "Even Before Odd" not in quant  # Other quant patterns stay off.
    assert "Pirate Loot" not in coding


def test_a_due_quant_review_goes_in_the_quant_list(client):
    log(client, "Pirate Loot (OpenQuant)", 30)
    _, coding, quant = panels(client)
    assert quant is not None and "Pirate Loot" in quant and "Review" in quant
    assert "Pirate Loot" not in coding


def test_the_switch_is_saved_and_shown(client, app):
    save(client, quant_on="1")
    assert 'name="quant_on" value="1" checked' in client.get("/settings").get_data(as_text=True)
    with app.app_context():
        assert get_db().execute("SELECT value FROM settings WHERE key = 'quant_on'").fetchone()["value"] == "1"
    save(client)
    assert 'name="quant_on" value="1" checked' not in client.get("/settings").get_data(as_text=True)


def test_quant_patterns_can_be_chosen_for_an_interview_and_a_custom_problem(client):
    for path in ("/interviews", "/problems/new"):
        html = client.get(path).get_data(as_text=True)
        assert "<summary>Quant patterns</summary>" in html and "Kelly and Bankroll" in html


def test_the_site_filter_covers_project_euler():
    link = "https://projecteuler.net/problem=10"
    assert is_hidden(link, ["Number Theory"], {"Number Theory"}, {("projecteuler", "advanced")})
    assert not is_hidden(link, ["Number Theory"], {"Number Theory"}, {("projecteuler", "core")})
    # Quant sites are not in the filter, so it never hides a quant problem.
    assert not is_hidden("https://openquant.co/questions/odd-flips", ["Counting and Symmetry"], set(),
                         {(site, kind) for site in FILTER_SITES for kind in KINDS})


# --- Older databases gain quant patterns and their switch ---

@pytest.mark.skipif(bool(os.environ.get("CODECOMPASS_TEST_PG")), reason="SQLite only")
def test_an_older_sqlite_database_accepts_quant_patterns(tmp_path):
    from codecompass.db import SCHEMA_PATH, init_db

    path = str(tmp_path / "old.sqlite")
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    old_schema = (schema.replace("'advanced', 'quant')", "'advanced')")
                  .replace("'advanced_on', 'quant_on', ", "'advanced_on', "))
    assert old_schema != schema
    old = sqlite3.connect(path)
    old.execute("PRAGMA foreign_keys = ON")
    old.executescript(old_schema)
    old.execute("""INSERT INTO patterns (id, name, category, tier, family, description, list_position)
                   VALUES (7, 'Stack', 'core', 'normal', 'Stacks', 'Use a stack.', 1)""")
    old.execute("INSERT INTO pattern_preferences (pattern_id, preference) VALUES (7, 'target')")
    old.commit()
    old.close()
    init_db(path)
    init_db(path)  # Safe to run again.
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("""INSERT INTO patterns (name, category, tier, family, description, list_position)
                    VALUES ('Optimal Stopping', 'quant', 'narrow', 'Decisions', 'Stop at the right time.', 2)""")
    conn.execute("INSERT INTO settings (key, value) VALUES ('quant_on', '1')")
    assert conn.execute("SELECT pattern_id, preference FROM pattern_preferences").fetchall() == [(7, "target")]
    # The other tables still refer to patterns, not to the copy made while widening it.
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE sql LIKE '%patterns_widening%'").fetchone()
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO pattern_preferences (pattern_id, preference) VALUES (999, 'target')")
    conn.close()


@pytest.mark.hosted_only
def test_an_older_hosted_database_accepts_quant_patterns_and_the_switch(app):
    from codecompass import pg

    with app.app_context():
        conn = get_db()
        schema = conn.execute("SELECT current_schema() AS s").fetchone()["s"]
        with conn:
            conn.execute("ALTER TABLE public.patterns DROP CONSTRAINT patterns_category_check")
            conn.execute("""ALTER TABLE public.patterns ADD CONSTRAINT patterns_category_check
                            CHECK (category IN ('core', 'advanced')) NOT VALID""")
            conn.execute("ALTER TABLE settings DROP CONSTRAINT settings_key_check")
            conn.execute("""ALTER TABLE settings ADD CONSTRAINT settings_key_check CHECK (key IN
                            ('starting_difficulty', 'advanced_on', 'very_hard_on', 'reviews_on', 'weekly_goal',
                             'hide_details'))""")
            conn.execute("DELETE FROM app_meta WHERE key = 'pg_schema'")
        pg.init_shared(app.config["DATABASE_URL"])
        pg._ready.clear()
        user_id = int(schema[1:])
        pg.ensure_user_schema(conn, user_id)
        pg._ready.clear()
        pg.ensure_user_schema(conn, user_id)  # Safe to run again.
        with conn:
            conn.execute("INSERT INTO settings (key, value) VALUES ('quant_on', '1')")
        definition = conn.execute(
            """SELECT pg_get_constraintdef(oid) AS d FROM pg_constraint
               WHERE conname = 'patterns_category_check' AND conrelid = 'public.patterns'::regclass""").fetchone()["d"]
        assert "quant" in definition

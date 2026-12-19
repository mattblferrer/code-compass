"""The settings page: starting difficulty, switches, pattern goals, and the site filter (R-13, R-32, R-36)."""
import os
import sqlite3

import pytest

from codecompass import queries
from codecompass.core.sites import FILTER_SITES, KINDS, is_hidden, problem_kind
from codecompass.db import get_db

ALL_SHOWN = {f"show:{site}:{kind}": "1" for site in FILTER_SITES for kind in KINDS}


def saved(app):
    with app.app_context():
        return queries.read_settings(get_db())


def test_defaults_shown_before_anything_is_saved(client):
    page = client.get("/settings").get_data(as_text=True)
    assert '<option value="easy" selected>' in page
    assert 'name="advanced_on" value="1" checked' not in page
    assert 'name="very_hard_on" value="1" checked' not in page
    assert page.count('<option value="" selected>No goal</option>') == 99
    # Every site switch, and Review problems (R-41), start on.
    assert page.count('value="1" checked>') == len(FILTER_SITES) * len(KINDS) + 1
    assert 'name="reviews_on" value="1" checked' in page
    assert 'href="/settings" aria-current="page"' in page


def test_saving_every_setting(client, app):
    form = {**ALL_SHOWN, "starting_difficulty": "medium", "advanced_on": "1",
            "pref:Stack": "target", "pref:Heap": "mastered", "pref:Tree DP": "target", "pref:Trie": ""}
    del form["show:cses:core"], form["show:codeforces:advanced"]
    response = client.post("/settings", data=form)
    assert response.status_code == 302
    assert saved(app) == {
        "settings": {"starting_difficulty": "medium", "advanced_on": "1", "quant_on": "0", "security_on": "0",
                     "very_hard_on": "0", "reviews_on": "0", "weekly_goal": "0", "hide_details": "0"},
        "preferences": {"Stack": "target", "Heap": "mastered", "Tree DP": "target"},
        "hidden": {("cses", "core"), ("codeforces", "advanced")},
    }
    page = client.get("/settings").get_data(as_text=True)
    assert "Settings saved." in page
    assert '<option value="medium" selected>' in page
    assert 'name="show:cses:core" value="1" checked' not in page
    assert 'name="show:cses:advanced" value="1" checked' in page
    # Patterns with a goal are listed before the folded Other patterns, so an advanced target shows.
    goals = page.split('id="pattern-goals"')[1].split("</fieldset>")[0]
    shown = goals.split("<details")[0]
    assert 'name="pref:Tree DP"' in shown and 'name="pref:Tree DP"' not in goals.split("<details")[1]


def test_saving_again_replaces_earlier_choices(client, app):
    client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "easy", "pref:Stack": "target"})
    client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "hard", "pref:Stack": "mastered",
                                   "very_hard_on": "1"})
    result = saved(app)
    assert result["preferences"] == {"Stack": "mastered"}
    assert result["settings"]["very_hard_on"] == "1"
    assert result["hidden"] == set()


def test_invalid_values_change_nothing(client, app):
    response = client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "impossible",
                                              "pref:Stack": "both"})
    page = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "Choose a starting difficulty." in page
    assert "Choose target, mastered, or neither for each pattern." in page
    assert saved(app) == {"settings": {}, "preferences": {}, "hidden": set()}


def test_a_pattern_has_one_goal(client):
    """Each pattern has a single choice, so it cannot be a target and mastered at once (R-32)."""
    page = client.get("/settings").get_data(as_text=True)
    assert page.count('name="pref:Stack"') == 1


def test_problem_kind_and_hidden_sites():
    advanced = {"Segment Tree and Fenwick Tree"}
    assert problem_kind(["Stack"], advanced) == "core"
    assert problem_kind(["Stack", "Segment Tree and Fenwick Tree"], advanced) == "advanced"
    hidden = {("cses", "core")}
    assert is_hidden("https://cses.fi/problemset/task/1068", ["Stack"], advanced, hidden)
    hackerrank = "https://www.hackerrank.com/challenges/balanced-brackets/problem"
    assert is_hidden(hackerrank, ["Stack"], advanced, {("hackerrank", "core")})
    assert not is_hidden(hackerrank, ["Stack"], advanced, hidden)
    assert not is_hidden("https://cses.fi/problemset/task/1648", ["Segment Tree and Fenwick Tree"], advanced, hidden)
    assert not is_hidden("https://leetcode.com/problems/two-sum/", ["Stack"], advanced, hidden)
    # Links to other sites, and problems without a link, are never hidden.
    assert not is_hidden("https://example.com/x", ["Stack"], advanced, {("leetcode", "core")})
    assert not is_hidden(None, ["Stack"], advanced, hidden)
    assert not is_hidden("https://cses.fi/problemset/task/1068", ["Stack"], advanced, set())


def test_every_page_offers_the_light_and_dark_toggle(client):
    for path in ("/", "/log", "/history", "/sync", "/profile", "/settings"):
        page = client.get(path).get_data(as_text=True)
        assert 'id="theme-toggle"' in page and "js/theme.js" in page
        # The saved choice is applied before the stylesheet loads, so the page never flashes. It is a
        # file, not a script in the page, so hosted mode's content policy allows it (security review).
        assert page.index("js/theme_early.js") < page.index("css/app.css") and "<script>" not in page


def test_dark_tokens_match_for_the_system_setting_and_the_toggle():
    import re
    from pathlib import Path

    css = (Path(__file__).parent.parent / "codecompass" / "static" / "css" / "app.css").read_text(encoding="utf-8")
    media = css.split('  :root:not([data-theme="light"]) {', 1)[1].split("}", 1)[0]
    chosen = css.split(':root[data-theme="dark"] {', 1)[1].split("}", 1)[0]
    tokens = lambda block: re.findall(r"(--[\w-]+|color-scheme):\s*([^;]+);", block)
    assert tokens(media) and tokens(media) == tokens(chosen)


def test_each_change_saves_in_the_background(client, app):
    """The page's script posts each change with X-Autosave and gets JSON back."""
    page = client.get("/settings").get_data(as_text=True)
    assert 'id="settings-form"' in page and 'id="autosave-status"' in page and "js/settings_autosave.js" in page
    response = client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "hard", "reviews_on": "1"},
                           headers={"X-Autosave": "1"})
    assert response.status_code == 200 and response.get_json() == {"saved": True}
    assert saved(app)["settings"]["starting_difficulty"] == "hard"
    # No "Settings saved." message waits for the next page; the status line said it.
    assert "Settings saved." not in client.get("/settings").get_data(as_text=True)


def test_a_bad_background_save_changes_nothing(client, app):
    response = client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "impossible"},
                           headers={"X-Autosave": "1"})
    assert response.status_code == 400
    assert response.get_json() == {"saved": False, "errors": {"starting_difficulty": "Choose a starting difficulty."}}
    assert saved(app) == {"settings": {}, "preferences": {}, "hidden": set()}


def test_weekly_goal_setting(client, app):
    """R-43: a whole number of problems a week, blank for none."""
    response = client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "easy", "weekly_goal": "10"})
    assert response.status_code == 302 and saved(app)["settings"]["weekly_goal"] == "10"
    assert 'value="10" placeholder="No goal"' in client.get("/settings").get_data(as_text=True)
    for bad in ("-1", "2.5", "101", "ten"):
        response = client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "easy", "weekly_goal": bad})
        assert response.status_code == 400, bad
        assert "Enter a whole number from 0 to 100" in response.get_data(as_text=True)
    client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "easy", "weekly_goal": ""})
    assert saved(app)["settings"]["weekly_goal"] == "0"



def test_a_database_from_before_the_weekly_goal_can_store_it(tmp_path):
    import sqlite3

    from codecompass.db import init_db

    path = str(tmp_path / "r41.sqlite")
    old = sqlite3.connect(path)
    old.execute("""CREATE TABLE settings (
        key TEXT PRIMARY KEY CHECK (key IN ('starting_difficulty', 'advanced_on', 'very_hard_on', 'reviews_on')),
        value TEXT NOT NULL)""")
    old.execute("INSERT INTO settings VALUES ('reviews_on', '0')")
    old.commit()
    old.close()
    init_db(path)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO settings VALUES ('weekly_goal', '5')")
    assert sorted(conn.execute("SELECT key, value FROM settings")) == [("reviews_on", "0"), ("weekly_goal", "5")]
    conn.close()


def test_every_page_lists_the_keyboard_shortcuts(client):
    """R-47: each page carries the shortcut list and its script; the log form has every outcome."""
    for path in ("/", "/log", "/history", "/settings", "/reviews", "/progress"):
        page = client.get(path).get_data(as_text=True)
        assert '<dialog id="shortcuts"' in page and "js/shortcuts.js" in page, path
    log_form = client.get("/log").get_data(as_text=True)
    for outcome in ("solved_alone", "solved_with_hints", "solved_after_solution", "not_solved"):
        assert f'name="outcome" value="{outcome}"' in log_form
    assert 'id="problem-search"' in log_form and 'id="attempt-form"' in log_form


def test_header_keeps_the_daily_pages_and_puts_the_rest_in_more(client):
    """The header shows the five daily pages; the less used ones are always in More, which
    also repeats History and Progress for narrower windows."""
    page = client.get("/sync").get_data(as_text=True)
    nav = page.split('<nav class="site-nav"', 1)[1].split("</nav>", 1)[0]
    bar, menu = nav.split('class="nav-more-menu"', 1)
    for label in ("Dashboard", "Reviews", "Log", "History", "Progress"):
        assert f">{label}</a>" in bar, label
    for label in ("Interviews", "Sync", "Profile", "Settings", "Help"):
        assert f">{label}</a>" in menu and f">{label}</a>" not in bar, label
    assert ">History</a>" in menu and ">Progress</a>" in menu
    assert ">Dashboard</a>" not in menu and ">Reviews</a>" not in menu
    assert '<summary aria-current="page"' in nav  # Sync is in More, so More is marked as the current page.


def test_whole_numbers_are_ascii_digits(client, app):
    """"²" passes str.isdigit() but not int(); it gets the usual message, not an error page."""
    response = client.post("/settings", data={**ALL_SHOWN, "starting_difficulty": "easy", "weekly_goal": "²"})
    assert response.status_code == 400 and "Enter a whole number from 0 to 100" in response.get_data(as_text=True)


def test_forms_take_their_limits_from_the_constants(client, monkeypatch):
    from codecompass.core import constants as c

    monkeypatch.setattr(c, "MAX_WEEKLY_GOAL", 50)
    monkeypatch.setattr(c, "PLAN_DAILY_MAX", 7)
    monkeypatch.setattr(c, "PLAN_DAILY_DEFAULT", 2)
    assert 'name="weekly_goal" min="0" max="50"' in client.get("/settings").get_data(as_text=True)
    interviews = client.get("/interviews").get_data(as_text=True)
    assert 'name="daily_target" min="1" max="7"' in interviews and 'value="2"' in interviews


# --- Older databases gain HackerRank's switches ---

@pytest.mark.skipif(bool(os.environ.get("CODECOMPASS_TEST_PG")), reason="SQLite only")
def test_an_older_sqlite_database_accepts_a_hidden_hackerrank(tmp_path):
    from codecompass.db import init_db

    path = str(tmp_path / "old.sqlite")
    old = sqlite3.connect(path)
    old.execute("""CREATE TABLE hidden_sites (
        site TEXT NOT NULL CHECK (site IN ('leetcode', 'codeforces', 'cses', 'atcoder')),
        category TEXT NOT NULL CHECK (category IN ('core', 'advanced')),
        PRIMARY KEY (site, category))""")
    old.execute("INSERT INTO hidden_sites VALUES ('cses', 'core')")
    old.commit()
    old.close()
    init_db(path)
    init_db(path)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO hidden_sites VALUES ('hackerrank', 'advanced')")
    assert sorted(conn.execute("SELECT site, category FROM hidden_sites")) == [
        ("cses", "core"), ("hackerrank", "advanced")]
    conn.close()


@pytest.mark.hosted_only
def test_an_older_account_schema_accepts_a_hidden_hackerrank(app):
    from codecompass import pg

    with app.app_context():
        conn = get_db()
        schema = conn.execute("SELECT current_schema() AS s").fetchone()["s"]
        with conn:
            conn.execute("ALTER TABLE hidden_sites DROP CONSTRAINT hidden_sites_site_check")
            conn.execute("""ALTER TABLE hidden_sites ADD CONSTRAINT hidden_sites_site_check CHECK (site IN
                            ('leetcode', 'codeforces', 'cses', 'atcoder'))""")
            conn.execute("DELETE FROM app_meta WHERE key = 'pg_schema'")
        pg._ready.clear()
        user_id = int(schema[1:])
        pg.ensure_user_schema(conn, user_id)
        pg._ready.clear()
        pg.ensure_user_schema(conn, user_id)  # Safe to run again.
        with conn:
            conn.execute("INSERT INTO hidden_sites (site, category) VALUES ('hackerrank', 'core')")
        assert conn.execute("SELECT 1 FROM hidden_sites WHERE site = 'hackerrank'").fetchone()

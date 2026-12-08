"""CryptoHack sync (R-33, R-34, R-64).

Recorded responses only (test_sync.py's `sites`): tests/data/sync/cryptohack.json keeps the
shape of CryptoHack's /api/user/<name>/ response fetched on 2026-12-08, with a fictional
username and invented solves, and cryptohack_no_user.json is its answer for an unknown
username. Each sync runs at 2026-11-01 12:00 UTC.
"""
import csv
import sqlite3
import urllib.error

import pytest

from codecompass import remote
from codecompass.core import constants as c
from codecompass.core import sync as rules
from test_sync import DAY, NOW, item_id, rows, sites, sync  # noqa: F401  (sites is a fixture)

ASCII = "https://cryptohack.org/challenges/general/#header-enc1"
HEX = "https://cryptohack.org/challenges/general/#header-enc2"
XOR = "https://cryptohack.org/challenges/general/#header-xor0"
FLAGS = "https://cryptohack.org/challenges/introduction/#header-fflags"
ORIGAMI = "https://cryptohack.org/challenges/ctf-archive/#header-origami-nns_ctf_20252025"
CATALOG = [
    ["Two Sum", "https://example.com/two-sum", "easy", "", "Test list", "Arrays and Hashing"],
    ["ASCII", ASCII, "easy", "5", "CryptoHack", "Encodings and Classical Ciphers"],
    ["Hex", HEX, "easy", "5", "CryptoHack", "Encodings and Classical Ciphers"],
    ["XOR Starter", XOR, "easy", "10", "CryptoHack", "XOR and Stream Ciphers"],
    ["Finding Flags", FLAGS, "easy", "2", "CryptoHack", "Scripting and Automation"],
]


@pytest.fixture
def catalog_path(tmp_path):
    path = tmp_path / "catalog.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["title", "link", "difficulty", "rating", "source", "patterns"])
        writer.writerows(CATALOG)
    return str(path)


def link(client, username="practice_user"):
    return client.post("/settings/accounts", data={"username:cryptohack": username})


def listed(app):
    return {(r["problem_link"], r["date"]): r for r in rows(app, "SELECT * FROM sync_items WHERE status = 'pending'")}


def test_first_sync_lists_every_solve_as_accepted_on_its_day(client, app, sites):
    link(client)
    page = sync(client)
    assert "CryptoHack: 6 new submissions to confirm." in page
    items = listed(app)
    assert set(items) == {
        (XOR, "2026-10-31"), (HEX, "2026-10-31"), ("cryptohack:Symmetric Ciphers/ECB Oracle", "2026-10-25"),
        (ORIGAMI, "2026-10-20"), (ASCII, "2026-09-15"), (FLAGS, "2026-09-15")}
    assert all(item["accepted"] == 1 for item in items.values())
    assert rows(app, "SELECT count(*) AS n FROM attempts")[0]["n"] == 0  # Nothing saved before an outcome.
    assert [url for url, _ in sites.requests] == ["https://cryptohack.org/api/user/practice_user/"]
    # Only solves: "not solved" is never offered for them.
    assert 'value="not_solved"' not in page.split('<ul class="sync-items">', 1)[1]


def test_solves_match_the_catalog_by_category_and_title_ignoring_case():
    known = {ASCII: "ASCII", "https://cryptohack.org/challenges/rsa/#header-ascii": "ASCII", "https://x.org/a": "A"}
    solves = [{"category": "general", "date": "01 Oct 2026", "name": "ascii", "points": 5},
              {"category": "RSA", "date": "02 Oct 2026", "name": "ASCII ", "points": 5},
              {"category": "Elliptic Curves", "date": "03 Oct 2026", "name": "ASCII", "points": 120},
              {"category": "General", "date": "not a date", "name": "ASCII", "points": 5}]
    out = rules.cryptohack_submissions(solves, 0, known)
    assert [(s["link"], s["date"], s["rating"]) for s in out] == [
        (ASCII, "2026-10-01", 5), ("https://cryptohack.org/challenges/rsa/#header-ascii", "2026-10-02", 5),
        ("cryptohack:Elliptic Curves/ASCII", "2026-10-03", 120)]


def test_a_later_sync_keeps_solves_from_the_day_before_the_previous_one(client, app, sites):
    link(client)
    sync(client)
    sites.now = NOW + 3 * DAY
    assert "CryptoHack: no new submissions." in sync(client)
    assert len(listed(app)) == 6
    # The day of the previous sync less one day (2026-10-31) is the first day kept.
    since = rules.sync_since(NOW, NOW + 3 * DAY)
    kept = rules.cryptohack_submissions([
        {"category": "General", "date": "30 Oct 2026", "name": "Hex", "points": 5},
        {"category": "General", "date": "31 Oct 2026", "name": "Hex", "points": 5}], since, {HEX: "Hex"})
    assert [s["date"] for s in kept] == ["2026-10-31"]


def test_a_solve_already_logged_that_day_is_not_listed(client, app, sites):
    client.post("/log", data={"problem": "Hex", "date": "2026-10-31", "outcome": c.SOLVED_ALONE,
                              "time_minutes": "", "time_seconds": "", "notes": ""})
    link(client)
    page = sync(client)
    assert "Hex" not in page.split('<ul class="sync-items">', 1)[1]


def test_a_known_solve_is_saved_with_the_chosen_outcome(client, app, sites):
    link(client)
    sync(client)
    client.post(f"/sync/items/{item_id(app, 'header-xor0')}", data={"outcome": c.SOLVED_WITH_HINTS})
    assert rows(app, """SELECT p.title, a.date, a.outcome, a.entry_method FROM attempts a
                        JOIN problems p ON p.id = a.problem_id""") == [
        {"title": "XOR Starter", "date": "2026-10-31", "outcome": c.SOLVED_WITH_HINTS, "entry_method": "sync"}]


def test_an_unmatched_solve_becomes_a_custom_problem_with_no_link(client, app, sites):
    link(client)
    page = sync(client)
    assert 'href="cryptohack:' not in page  # The stand-in link is never shown as a link.
    item = item_id(app, "ECB Oracle")
    form = client.get(f"/sync/items/{item}").get_data(as_text=True)
    assert "ECB Oracle" in form
    response = client.post(f"/sync/items/{item}", data={"details": "1", "outcome": c.SOLVED_ALONE,
                                                       "difficulty": "medium",
                                                       "patterns": ["Block Cipher Modes and Padding"]})
    assert response.status_code == 302
    assert rows(app, "SELECT title, link, difficulty, rating, is_custom FROM problems WHERE title = 'ECB Oracle'") == [
        {"title": "ECB Oracle", "link": None, "difficulty": "medium", "rating": 60, "is_custom": 1}]


def test_an_unmatched_solve_takes_its_level_from_its_points():
    item = {"rating": 60, "tags": []}
    assert rules.new_problem_details("cryptohack", item, [])["difficulty"] == "medium"
    for points, level in ((30, "easy"), (35, "medium"), (100, "hard"), (120, "very hard")):
        assert rules.new_problem_details("cryptohack", {"rating": points}, [])["difficulty"] == level


def test_an_archive_solve_links_to_its_challenge_and_asks_for_the_level(client, app, sites):
    """The CTF Archive shows no points, so the user supplies the level (docs/rules.md)."""
    link(client)
    sync(client)
    item = item_id(app, "ctf-archive")
    assert rows(app, "SELECT title, rating FROM sync_items WHERE id = ?", item) == [
        {"title": "Origami (NNS CTF 2025)", "rating": None}]
    response = client.post(f"/sync/items/{item}", data={"details": "1", "outcome": c.SOLVED_ALONE,
                                                       "patterns": ["Encodings and Classical Ciphers"]})
    assert response.status_code == 400 and "Choose a difficulty." in response.get_data(as_text=True)
    response = client.post(f"/sync/items/{item}", data={"details": "1", "outcome": c.SOLVED_ALONE,
                                                       "difficulty": "hard",
                                                       "patterns": ["Encodings and Classical Ciphers"]})
    assert response.status_code == 302
    assert rows(app, "SELECT link, difficulty FROM problems WHERE title = 'Origami (NNS CTF 2025)'") == [
        {"link": ORIGAMI, "difficulty": "hard"}]


def test_cryptohack_has_no_rating_history(client, app, sites):
    link(client)
    sync(client)
    assert rows(app, "SELECT count(*) AS n FROM rating_history")[0]["n"] == 0
    page = client.get("/profile").get_data(as_text=True)
    assert "CryptoHack has no contests, so it has no rating history." in page
    assert "https://cryptohack.org/user/practice_user/" in page


def test_an_unknown_username_says_so(client, app, sites):
    link(client, "nobody")
    page = sync(client)
    assert "CryptoHack: no user named nobody was found. Check the username in settings." in page
    assert rows(app, "SELECT last_synced FROM linked_accounts") == [{"last_synced": None}]


def test_a_refused_sync_stops_and_changes_nothing(client, app, sites):
    link(client)
    sites.fail["/api/user/practice_user/"] = urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
    page = sync(client)
    assert "CryptoHack refused the request, so the CryptoHack sync stopped. Try again later." in page
    assert listed(app) == {}
    assert len(sites.requests) == 1  # Never retried.


def test_a_reply_that_is_not_the_users_solves_fails(sites, monkeypatch):
    monkeypatch.setattr(remote, "fetch", lambda url, data=None: b'{"username": "x"}')
    with pytest.raises(remote.RequestFailed) as error:
        remote.sync("cryptohack", "x", 0)
    assert (error.value.kind, error.value.site) == ("failed", "CryptoHack")


def test_requests_to_cryptohack_are_spaced_two_seconds_apart(client, sites, no_waiting, monkeypatch):
    monkeypatch.setattr(remote, "clock", lambda: 100.0)  # No time passes between requests.
    link(client)
    sync(client)
    sync(client)
    assert no_waiting == [2.0]


def test_no_request_without_a_sync(client, sites):
    link(client)
    for path in ("/", "/sync", "/settings", "/profile", "/log"):
        client.get(path)
    assert sites.requests == []


def test_an_older_sqlite_database_accepts_a_cryptohack_username(tmp_path):
    from codecompass.db import SCHEMA_PATH, init_db

    path = str(tmp_path / "old.sqlite")
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    old_schema = schema.replace("'leetcode', 'cryptohack')", "'leetcode')")
    assert old_schema != schema
    old = sqlite3.connect(path)
    old.executescript(old_schema)
    old.execute("INSERT INTO linked_accounts (site, username, last_synced) VALUES ('atcoder', 'a', '2026-11-01')")
    old.commit()
    old.close()
    init_db(path)
    init_db(path)  # Safe to run again.
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO linked_accounts (site, username) VALUES ('cryptohack', 'c')")
    assert conn.execute("SELECT site, username, last_synced FROM linked_accounts ORDER BY site").fetchall() == [
        ("atcoder", "a", "2026-11-01"), ("cryptohack", "c", None)]
    conn.close()


@pytest.mark.hosted_only
def test_an_older_hosted_account_accepts_a_cryptohack_username(app):
    from codecompass import pg
    from codecompass.db import get_db

    with app.app_context():
        conn = get_db()
        schema = conn.execute("SELECT current_schema() AS s").fetchone()["s"]
        with conn:
            conn.execute("ALTER TABLE linked_accounts DROP CONSTRAINT linked_accounts_site_check")
            conn.execute("""ALTER TABLE linked_accounts ADD CONSTRAINT linked_accounts_site_check
                            CHECK (site IN ('codeforces', 'atcoder', 'leetcode'))""")
            conn.execute("DELETE FROM app_meta WHERE key = 'pg_schema'")  # As before the update.
        pg._ready.clear()
        pg.ensure_user_schema(conn, int(schema[1:]))
        with conn:
            conn.execute("INSERT INTO linked_accounts (site, username) VALUES ('cryptohack', 'c')")
        assert conn.execute("SELECT username FROM linked_accounts WHERE site = 'cryptohack'").fetchone()["username"] \
            == "c"

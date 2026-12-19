"""Security patterns: their switch, their own list and level, their sites, and older databases (R-64)."""
import csv
import os
import sqlite3
from datetime import date, timedelta

import pytest

from codecompass.core import constants as c
from codecompass.core.catalog_rows import DataFileError, parse_catalog
from codecompass.core.problem_refs import from_id, from_link, short_id
from codecompass.core.sites import FILTER_SITES, KINDS, is_hidden, site_label
from codecompass.core.validation import MESSAGES, validate_problem
from codecompass.db import get_db
from codecompass.picker import find_by_ref
from codecompass.state import Snapshot

ALL_SHOWN = {f"show:{site}:{kind}": "1" for site in FILTER_SITES for kind in KINDS}

ASCII = "https://cryptohack.org/challenges/general/#header-ascii"
SQLI = "https://portswigger.net/web-security/sql-injection/lab-retrieve-hidden-data"
SECURITY_CATALOG = [
    ["Two Sum", "https://example.com/two-sum", "easy", "", "Test list", "Arrays and Hashing"],
    ["Valid Parentheses", "https://example.com/parens", "easy", "", "Test list", "Stack"],
    ["Even Before Odd", "https://openquant.co/questions/even-before-odd", "easy", "", "OpenQuant",
     "Counting and Symmetry"],
    ["Odd Flips", "https://openquant.co/questions/odd-flips", "easy", "", "OpenQuant", "Counting and Symmetry"],
    ["Same Birthday", "https://openquant.co/questions/same-birthday", "easy", "", "OpenQuant", "Counting and Symmetry"],
    ["ASCII", ASCII, "easy", "5", "CryptoHack", "Encodings and Classical Ciphers"],
    ["Hex", "https://cryptohack.org/challenges/general/#header-hex", "easy", "5", "CryptoHack",
     "Encodings and Classical Ciphers"],
    ["XOR Starter", "https://cryptohack.org/challenges/general/#header-xorstarter", "easy", "10", "CryptoHack",
     "XOR and Stream Ciphers"],
    ["Convert hex to base64", "https://cryptopals.com/sets/1/challenges/1", "easy", "", "Cryptopals",
     "Encodings and Classical Ciphers"],
    ["Byte-at-a-time ECB decryption (Simple)", "https://cryptopals.com/sets/2/challenges/12", "easy", "", "Cryptopals",
     "Block Cipher Modes and Padding"],
    ["SQL injection vulnerability in WHERE clause allowing retrieval of hidden data", SQLI, "easy", "",
     "PortSwigger Web Security Academy", "Injection"],
    ["SQLi 1", "https://pwn.college/intro-to-cybersecurity/web-security/#sqli-pin", "easy", "", "pwn.college",
     "Injection"],
]
SECURITY_TITLES = ("ASCII", "Hex", "XOR Starter", "Convert hex to base64", "Byte-at-a-time ECB", "SQL injection",
                   "SQLi 1")
CODING_TITLES = ("Two Sum", "Valid Parentheses")
QUANT_TITLES = ("Even Before Odd", "Odd Flips", "Same Birthday")


@pytest.fixture
def catalog_path(tmp_path):
    path = tmp_path / "catalog.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["title", "link", "difficulty", "rating", "source", "patterns"])
        writer.writerows(SECURITY_CATALOG)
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


def panel(html, name):
    marker = f'id="{name}-panel"'
    return html.split(marker, 1)[1].split("</section>", 1)[0] if marker in html else None


def panels(client):
    """The dashboard, and its coding list with the problem it starts with, and its quant and
    security lists (None when a list is not shown)."""
    html = client.get("/").get_data(as_text=True)
    start = html.split('id="today"', 1)[1].split("</section>", 1)[0]
    return html, start + panel(html, "next"), panel(html, "quant"), panel(html, "security")


def test_security_is_off_by_default(client):
    html, coding, quant, security = panels(client)
    assert security is None and "Security level" not in html
    assert not any(title in coding for title in SECURITY_TITLES)
    assert "XOR and Stream Ciphers" not in html  # An inactive pattern with no attempts is not on the map.


def test_turning_security_on_gives_it_a_list_of_its_own(client):
    save(client, security_on="1")
    html, coding, quant, security = panels(client)
    assert security is not None and "Security level</dt><dd>Easy" in html
    assert any(title in security for title in SECURITY_TITLES)
    assert not any(title in security for title in CODING_TITLES + QUANT_TITLES)
    assert not any(title in coding for title in SECURITY_TITLES)
    assert quant is None  # Quant stays off.
    assert "XOR and Stream Ciphers" in html


def test_security_and_quant_lists_can_both_be_shown(client):
    save(client, security_on="1", quant_on="1")
    _, coding, quant, security = panels(client)
    assert quant is not None and security is not None
    assert not any(title in quant for title in SECURITY_TITLES)
    assert not any(title in security for title in QUANT_TITLES)


def test_the_security_level_comes_only_from_security_attempts(client):
    save(client, security_on="1", quant_on="1")
    for label, days in (("ASCII (CryptoHack)", 6), ("Hex (CryptoHack)", 5), ("XOR Starter (CryptoHack)", 4)):
        log(client, label, days)
    html, _, _, _ = panels(client)
    # Three easy security problems solved alone move the security level up a step (R-13); the
    # coding and quant levels, with no attempts of their own, stay at the starting difficulty.
    assert "Security level</dt><dd>Medium" in html
    assert "Current level</dt><dd>Easy" in html
    assert "Quant level</dt><dd>Easy" in html


def test_quant_attempts_leave_the_security_level_alone(client):
    save(client, security_on="1", quant_on="1")
    for label, days in (("Even Before Odd (OpenQuant)", 6), ("Odd Flips (OpenQuant)", 5),
                        ("Same Birthday (OpenQuant)", 4)):
        log(client, label, days)
    html, _, _, _ = panels(client)
    assert "Quant level</dt><dd>Medium" in html
    assert "Security level</dt><dd>Easy" in html


def test_a_security_target_shows_the_list_with_the_switch_off(client):
    save(client, **{"pref:Block Cipher Modes and Padding": "target"})
    _, coding, _, security = panels(client)
    assert security is not None and "Byte-at-a-time ECB" in security
    assert "XOR Starter" not in security  # Other security patterns stay off.
    assert "Byte-at-a-time ECB" not in coding


def test_a_due_security_review_goes_in_the_security_list(client):
    log(client, "XOR Starter (CryptoHack)", 30)
    _, coding, quant, security = panels(client)
    assert security is not None and "XOR Starter" in security and "Due for another try" in security
    assert "XOR Starter" not in coding and quant is None


def test_the_switch_is_saved_and_shown(client, app):
    save(client, security_on="1")
    assert 'name="security_on" value="1" checked' in client.get("/settings").get_data(as_text=True)
    with app.app_context():
        assert get_db().execute("SELECT value FROM settings WHERE key = 'security_on'").fetchone()["value"] == "1"
    save(client)
    assert 'name="security_on" value="1" checked' not in client.get("/settings").get_data(as_text=True)


def test_the_log_page_shows_the_security_list(client):
    save(client, security_on="1")
    html = client.get("/log").get_data(as_text=True)
    assert "Security practice" in html
    side = html.split('id="security-practice-heading"', 1)[1]
    assert any(title in side for title in SECURITY_TITLES)


def test_an_interview_with_only_security_patterns_leaves_the_other_lists_alone(client, app):
    save(client, security_on="1", quant_on="1")
    client.post("/interviews", data={"company": "Acme", "date": ago(-5), "target_difficulty": "",
                                     "patterns": ["Injection"]})
    with app.app_context():
        snap = Snapshot(get_db(), date.today().isoformat())
    assert snap.interview["plan"] == ["Injection"]


def test_an_interview_without_patterns_plans_every_kind(client, app):
    save(client, security_on="1", quant_on="1")
    assert client.post("/interviews", data={"company": "Acme", "date": ago(-5),
                                            "target_difficulty": ""}).status_code == 302
    with app.app_context():
        snap = Snapshot(get_db(), date.today().isoformat())
    kinds = {snap.pattern_kind(name) for name in snap.interview["plan"]}
    assert kinds == {"coding", "quant", "security"}
    page = client.get(f"/interviews/{snap.interviews[0]['id']}/plan").get_data(as_text=True)
    assert any(name in page for name in snap.security)


def test_security_patterns_can_be_chosen_for_an_interview_and_a_custom_problem(client):
    for path in ("/interviews", "/problems/new"):
        html = client.get(path).get_data(as_text=True)
        assert "<summary>Security patterns</summary>" in html and "Heap Exploitation" in html


def test_a_custom_problem_cannot_mix_quant_and_security_patterns(client, app):
    response = client.post("/problems/new", data={"title": "Mixed", "difficulty": "easy", "link": "",
                                                  "patterns": ["Counting and Symmetry", "Injection"]})
    assert response.status_code == 400
    assert MESSAGES["pattern_kinds"] in response.get_data(as_text=True)
    with app.app_context():
        assert get_db().execute("SELECT 1 FROM problems WHERE title = 'Mixed'").fetchone() is None


def test_the_validator_checks_kinds_only_with_categories():
    categories = {"Counting and Symmetry": "quant", "Injection": "security", "Stack": "core"}
    data = {"title": "Mixed", "difficulty": "easy"}
    _, errors = validate_problem(data, ["Counting and Symmetry", "Injection"], categories)
    assert errors == {"patterns": MESSAGES["pattern_kinds"]}
    _, errors = validate_problem(data, ["Stack", "Injection"], categories)
    assert errors == {}
    _, errors = validate_problem(data, ["Counting and Symmetry", "Injection"], set(categories))
    assert errors == {}  # Names alone cannot tell the kinds apart.


def test_the_catalog_refuses_a_problem_with_quant_and_security_patterns():
    categories = {"Counting and Symmetry": "quant", "Injection": "security"}
    rows = [{"title": "Mixed", "link": "https://example.com/mixed", "difficulty": "very hard", "rating": "",
             "source": "Test", "patterns": "Counting and Symmetry; Injection"}]
    with pytest.raises(DataFileError, match="both quant and security"):
        parse_catalog(rows, categories)
    # A security problem may be very hard with only security patterns, as a quant one may.
    rows[0]["patterns"] = "Injection"
    assert parse_catalog(rows, categories)[0]["difficulty"] == "very hard"


# --- Sites (R-38) ---

@pytest.mark.parametrize("typed, site, stored, label", [
    ("https://cryptohack.org/challenges/general/#header-ascii", "cryptohack", ASCII, "CryptoHack general/ascii"),
    ("cryptohack.org/challenges/General/#ascii", "cryptohack", ASCII, "CryptoHack general/ascii"),
    ("https://cryptopals.com/sets/2/challenges/12", "cryptopals", "https://cryptopals.com/sets/2/challenges/12",
     "Cryptopals 12"),
    ("https://cryptopals.com/sets/8/challenges/57.txt", "cryptopals",
     "https://cryptopals.com/sets/8/challenges/57.txt", "Cryptopals 57"),
    ("https://portswigger.net/web-security/sql-injection/lab-retrieve-hidden-data?ref=x", "portswigger", SQLI,
     "PortSwigger retrieve-hidden-data"),
    ("https://portswigger.net/web-security/cross-site-scripting/reflected/lab-html-context-nothing-encoded",
     "portswigger",
     "https://portswigger.net/web-security/cross-site-scripting/reflected/lab-html-context-nothing-encoded",
     "PortSwigger html-context-nothing-encoded"),
    ("https://portswigger.net/web-security/websockets/cross-site-websocket-hijacking/lab", "portswigger",
     "https://portswigger.net/web-security/websockets/cross-site-websocket-hijacking/lab",
     "PortSwigger cross-site-websocket-hijacking"),
    ("https://pwn.college/intro-to-cybersecurity/web-security/#sqli-pin", "pwncollege",
     "https://pwn.college/intro-to-cybersecurity/web-security/#sqli-pin", "pwn.college web-security/sqli-pin"),
])
def test_security_links_are_stored_in_one_form(typed, site, stored, label):
    assert from_link(typed) == (site, stored)
    assert short_id(stored) == label


@pytest.mark.parametrize("link", [
    "https://cryptohack.org/challenges/general/",  # A category page, with no challenge.
    "https://cryptopals.com/sets/1/challenges/12",  # Challenge 12 is in set 2.
    "https://cryptopals.com/sets/9/challenges/67",
    "https://portswigger.net/web-security/sql-injection",  # A topic page, not a lab.
    "https://pwn.college/intro-to-cybersecurity/web-security/",  # A module page, with no challenge.
])
def test_pages_that_are_not_one_challenge_are_not_recognized(link):
    assert from_link(link) is None


def test_security_ids():
    assert from_id("cryptohack", "general/ascii") == ASCII
    assert from_id("cryptopals", "12") == "https://cryptopals.com/sets/2/challenges/12"
    assert from_id("cryptopals", "60") == "https://cryptopals.com/sets/8/challenges/60.txt"
    assert from_id("cryptopals", "67") is None and from_id("cryptopals", "0") is None
    assert from_id("portswigger", "sql-injection/lab-retrieve-hidden-data") == SQLI
    assert from_id("portswigger", "retrieve-hidden-data") is None
    assert from_id("pwncollege", "intro-to-cybersecurity/web-security/sqli-pin") == (
        "https://pwn.college/intro-to-cybersecurity/web-security/#sqli-pin")
    assert from_id("pwncollege", "web-security/sqli-pin") is None


def test_security_problems_are_found_by_id_and_link(app):
    cases = [("cryptohack", "general/ascii", "ASCII"), ("cryptohack", ASCII, "ASCII"),
             ("cryptopals", "1", "Convert hex to base64"), ("portswigger", SQLI, SECURITY_CATALOG[10][0]),
             ("pwncollege", "intro-to-cybersecurity/web-security/sqli-pin", "SQLi 1")]
    with app.app_context():
        for site, ref, title in cases:
            found = find_by_ref(get_db(), site, ref)
            assert found["row"] and found["row"]["title"] == title, (site, ref)
    assert site_label(ASCII) == "CryptoHack" and site_label(SQLI) == "PortSwigger"


def test_the_site_filter_never_hides_a_security_problem():
    everything = {(site, kind) for site in FILTER_SITES for kind in KINDS}
    assert not is_hidden(ASCII, ["Encodings and Classical Ciphers"], set(), everything)
    assert not is_hidden(SQLI, ["Injection"], set(), everything)


# --- Older databases gain security patterns and their switch ---

@pytest.mark.skipif(bool(os.environ.get("CODECOMPASS_TEST_PG")), reason="SQLite only")
def test_an_older_sqlite_database_accepts_security_patterns(tmp_path):
    from codecompass.db import SCHEMA_PATH, init_db

    path = str(tmp_path / "old.sqlite")
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    old_schema = (schema.replace("'quant', 'security')", "'quant')")
                  .replace("'quant_on', 'security_on', ", "'quant_on', "))
    assert old_schema != schema
    old = sqlite3.connect(path)
    old.execute("PRAGMA foreign_keys = ON")
    old.executescript(old_schema)
    old.execute("""INSERT INTO patterns (id, name, category, tier, family, description, list_position)
                   VALUES (7, 'Stack', 'core', 'normal', 'Stacks', 'Use a stack.', 1)""")
    old.execute("INSERT INTO pattern_preferences (pattern_id, preference) VALUES (7, 'target')")
    old.execute("INSERT INTO settings (key, value) VALUES ('quant_on', '1')")
    old.commit()
    old.close()
    init_db(path)
    init_db(path)  # Safe to run again.
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("""INSERT INTO patterns (name, category, tier, family, description, list_position)
                    VALUES ('Injection', 'security', 'broad', 'Web', 'Escape the input.', 2)""")
    conn.execute("INSERT INTO settings (key, value) VALUES ('security_on', '1')")
    assert conn.execute("SELECT pattern_id, preference FROM pattern_preferences").fetchall() == [(7, "target")]
    assert conn.execute("SELECT value FROM settings WHERE key = 'quant_on'").fetchone() == ("1",)
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()


@pytest.mark.hosted_only
def test_an_older_hosted_database_accepts_security_patterns_and_the_switch(app):
    from codecompass import pg

    with app.app_context():
        conn = get_db()
        schema = conn.execute("SELECT current_schema() AS s").fetchone()["s"]
        with conn:
            conn.execute("ALTER TABLE public.patterns DROP CONSTRAINT patterns_category_check")
            conn.execute("""ALTER TABLE public.patterns ADD CONSTRAINT patterns_category_check
                            CHECK (category IN ('core', 'advanced', 'quant')) NOT VALID""")
            conn.execute("ALTER TABLE settings DROP CONSTRAINT settings_key_check")
            conn.execute("""ALTER TABLE settings ADD CONSTRAINT settings_key_check CHECK (key IN
                            ('starting_difficulty', 'advanced_on', 'quant_on', 'very_hard_on', 'reviews_on',
                             'weekly_goal', 'hide_details'))""")
            conn.execute("DELETE FROM app_meta WHERE key = 'pg_schema'")
        pg.init_shared(app.config["DATABASE_URL"])
        pg._ready.clear()
        user_id = int(schema[1:])
        pg.ensure_user_schema(conn, user_id)
        pg._ready.clear()
        pg.ensure_user_schema(conn, user_id)  # Safe to run again.
        with conn:
            conn.execute("INSERT INTO settings (key, value) VALUES ('security_on', '1')")
        definition = conn.execute(
            """SELECT pg_get_constraintdef(oid) AS d FROM pg_constraint
               WHERE conname = 'patterns_category_check' AND conrelid = 'public.patterns'::regclass""").fetchone()["d"]
        assert "security" in definition


# --- The shipped catalog ---

SECURITY_SOURCES = {"CryptoHack": 246, "Cryptopals": 66, "PortSwigger Web Security Academy": 279, "pwn.college": 653}


def shipped_security_rows():
    from codecompass import catalog

    categories = {p["name"]: p["category"] for p in catalog.read_rows(catalog.DATA_DIR / "patterns.csv")}
    rows = parse_catalog(catalog.read_rows(catalog.DATA_DIR / "catalog.csv"), categories, "catalog.csv")
    return [r for r in rows if r["source"] in SECURITY_SOURCES], categories


def test_shipped_security_challenges_match_the_sources():
    """docs/rules.md, Catalog sources and Security sources: every challenge of each site, at its level."""
    rows, categories = shipped_security_rows()
    counts = {source: sum(r["source"] == source for r in rows) for source in SECURITY_SOURCES}
    assert counts == SECURITY_SOURCES
    for row in rows:
        assert {categories[p] for p in row["patterns"]} == {"security"}, row["title"]
        assert from_link(row["link"])[1] == row["link"], row["link"]  # Stored in its one form.
        if row["source"] == "CryptoHack":
            points = row["rating"]
            assert row["difficulty"] == ("easy" if points <= 30 else "medium" if points <= 60
                                         else "hard" if points <= 100 else "very hard"), row["title"]
        elif row["source"] == "Cryptopals":
            in_set = int(row["link"].split("/sets/")[1].split("/")[0])
            assert row["difficulty"] == {1: "easy", 2: "medium", 3: "hard", 4: "very hard"}[(in_set + 1) // 2]
        elif row["source"] == "PortSwigger Web Security Academy":
            assert row["difficulty"] in {"easy", "medium", "hard"}
        else:
            dojo = row["link"].split("/")[3]
            assert row["difficulty"] == {"linux-luminarium": "easy", "intro-to-cybersecurity": "easy",
                                         "program-security": "medium", "system-security": "hard",
                                         "software-exploitation": "very hard"}[dojo]


def test_cryptohack_archive_challenges_are_kept_for_the_custom_form_only():
    """The CTF Archive shows no points, so it is in the unmapped list rather than the catalog (R-64)."""
    from codecompass import catalog

    archive = [r for r in catalog.read_rows(catalog.DATA_DIR / "reserve_unmapped.csv")
               if r["link"].startswith("https://cryptohack.org/challenges/ctf-archive/")]
    assert len(archive) == 76 and all(r["difficulty"] == "" for r in archive)
    assert archive == catalog.read_rows(catalog.DATA_DIR / "security_unmapped.csv")
    shipped = {r["link"] for r in catalog.read_rows(catalog.DATA_DIR / "catalog.csv")}
    assert not shipped & {r["link"] for r in archive}

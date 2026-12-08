"""Load the pattern list, problem catalog, and reserve from the data files at each start."""
import csv
import hashlib
import json
import secrets
from datetime import date
from pathlib import Path

import click

from .core import constants as c
from .core.catalog_rows import parse_catalog, parse_patterns
from .core import companies as presets
from .core import resources as guides
from .core.reserve import (UNMAPPED_HEADER, atcoder_rows, atcoder_unmapped, projecteuler_rows, projecteuler_unmapped,
                           reserve_rows, unmapped_rows)
from .db import open_db
from .queries import CATALOG_VERSION

DATA_DIR = Path(__file__).with_name("data")
RESOURCES_DOC = Path(__file__).resolve().parent.parent / "docs" / "resources.md"
COMPANIES_DOC = Path(__file__).resolve().parent.parent / "docs" / "companies.md"
HEADER = ["title", "link", "difficulty", "rating", "source", "patterns"]

# Change this when the loader's behavior changes, so unchanged files load again.
LOADER_VERSION = "2"


def read_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fingerprint(*paths):
    """A hash of the loader version and each file's bytes, so unchanged files can be skipped."""
    digest = hashlib.sha256(LOADER_VERSION.encode())
    for path in paths:
        digest.update(b"\0")
        if path:
            digest.update(str(Path(path).name).encode())
            digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def load(conn, patterns_path, catalog_path, reserve_path=None):
    """Add or update patterns by name, and catalog and reserve problems by link.

    Attempts and custom problems are left alone. A reserve row whose link is in
    the catalog is skipped, so the catalog's reviewed entry wins (R-37). A problem
    missing from both files is deleted if it has no attempts, and otherwise kept
    but taken out of the catalog and reserve. Raises DataFileError, and changes
    nothing, if a file is invalid.
    """
    patterns = parse_patterns(read_rows(patterns_path), Path(patterns_path).name)
    categories = {p["name"]: p["category"] for p in patterns}
    problems = parse_catalog(read_rows(catalog_path), categories, Path(catalog_path).name)
    reserve = []
    if reserve_path:
        reserve = parse_catalog(read_rows(reserve_path), categories, Path(reserve_path).name, reserve=True)
    main_links = {p["link"] for p in problems}
    reserve = [p for p in reserve if p["link"] not in main_links]

    hosted = getattr(conn, "hosted", False)
    with conn:
        if hosted:
            # Shared problems change only here (schema_pg_shared.sql).
            conn.execute("SET LOCAL codecompass.catalog = 'on'")
        for position, p in enumerate(patterns, start=1):
            conn.execute(
                """INSERT INTO patterns (name, category, tier, family, description, list_position)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (name) DO UPDATE SET category = excluded.category, tier = excluded.tier,
                       family = excluded.family, description = excluded.description,
                       list_position = excluded.list_position""",
                (p["name"], p["category"], p["tier"], p["family"], p["description"], position),
            )
        pattern_ids = {row["name"]: row["id"] for row in conn.execute("SELECT id, name FROM patterns")}
        # In hosted mode, accounts' custom problems stay theirs (R-52); a catalog entry with the
        # same link is added beside them.
        existing = {row["link"]: row["id"] for row in conn.execute(
            "SELECT id, link FROM problems WHERE link IS NOT NULL" + (" AND owner IS NULL" if hosted else ""))}

        updates, inserts = [], []
        entries = [(p, position, None) for position, p in enumerate(problems, start=1)]
        entries += [(p, None, position) for position, p in enumerate(reserve, start=1)]
        for p, catalog_position, reserve_position in entries:
            values = (p["title"], p["difficulty"], p["rating"], p["source"], catalog_position, reserve_position)
            if p["link"] in existing:
                updates.append(values + (existing[p["link"]],))
            else:
                inserts.append(values + (p["link"],))
        # New problems go in together, in file order, then their ids are read back by link:
        # one round trip per batch instead of one per problem, which matters on a hosted database.
        conn.executemany(
            """INSERT INTO problems (title, difficulty, rating, source, catalog_position, reserve_position,
                   link, is_custom) VALUES (?, ?, ?, ?, ?, ?, ?, 0)""",
            inserts,
        )
        if inserts:
            existing = {row["link"]: row["id"] for row in conn.execute(
                "SELECT id, link FROM problems WHERE link IS NOT NULL" + (" AND owner IS NULL" if hosted else ""))}
        links = [(existing[p["link"]], pattern_ids[name]) for p, _, _ in entries for name in p["patterns"]]
        conn.executemany(
            """UPDATE problems SET title = ?, difficulty = ?, rating = ?, source = ?, catalog_position = ?,
                   reserve_position = ?, is_custom = 0 WHERE id = ?""",
            updates,
        )
        conn.executemany("DELETE FROM problem_patterns WHERE problem_id = ?", [(u[-1],) for u in updates])
        conn.executemany("INSERT INTO problem_patterns (problem_id, pattern_id) VALUES (?, ?)", links)

        kept = main_links | {p["link"] for p in reserve}
        stale = [
            row for row in conn.execute(
                """SELECT id, link FROM problems
                   WHERE is_custom = 0 AND (catalog_position IS NOT NULL OR reserve_position IS NOT NULL)"""
            )
            if row["link"] not in kept
        ]
        for row in stale:
            if hosted:
                # Any account may have attempts, notes, or links on it, so it is kept.
                conn.execute(
                    "UPDATE problems SET catalog_position = NULL, reserve_position = NULL WHERE id = ?", (row["id"],)
                )
                continue
            has_attempts = conn.execute(
                """SELECT 1 FROM attempts WHERE problem_id = ? OR review_of_problem_id = ?
                   UNION SELECT 1 FROM problem_notes WHERE problem_id = ?
                   UNION SELECT 1 FROM problem_links WHERE problem_id = ? LIMIT 1""",
                (row["id"], row["id"], row["id"], row["id"]),
            ).fetchone()  # Attempts, or the user's notes or links (R-45), keep the problem.
            if has_attempts:
                conn.execute(
                    "UPDATE problems SET catalog_position = NULL, reserve_position = NULL WHERE id = ?", (row["id"],)
                )
            else:
                conn.execute("DELETE FROM problems WHERE id = ?", (row["id"],))

        # Requests keep the catalog and reserve between them under this version (state.py), so
        # anything that changes those rows must give them a new one, as this does.
        conn.execute(
            """INSERT INTO app_meta (key, value) VALUES (?, ?)
               ON CONFLICT (key) DO UPDATE SET value = excluded.value""",
            (CATALOG_VERSION, secrets.token_hex(16)),
        )


# Hosted mode: held while one app instance checks and loads the shared catalog.
CATALOG_LOCK = 726357


def load_if_changed(conn, patterns_path, catalog_path, reserve_path=None):
    """Load the files unless they are unchanged since the last load. Returns True if loaded.

    In hosted mode several instances can start at once after a deploy. A lock held for the
    whole check and load makes the others wait, then find the new fingerprint and skip, so
    no two add the same shared problems. It is a session lock, since load commits as it goes.
    """
    stamp = fingerprint(patterns_path, catalog_path, reserve_path)
    hosted = getattr(conn, "hosted", False)
    if hosted:
        conn.execute("SELECT pg_advisory_lock(?)", (CATALOG_LOCK,))
    try:
        row = conn.execute("SELECT value FROM app_meta WHERE key = 'data_fingerprint'").fetchone()
        if row and row["value"] == stamp:
            return False
        load(conn, patterns_path, catalog_path, reserve_path)
        with conn:
            conn.execute(
                """INSERT INTO app_meta (key, value) VALUES ('data_fingerprint', ?)
                   ON CONFLICT (key) DO UPDATE SET value = excluded.value""",
                (stamp,),
            )
        return True
    finally:
        if hosted:
            conn.rollback()  # Ends any read left open, so the unlock below is not held back.
            conn.execute("SELECT pg_advisory_unlock(?)", (CATALOG_LOCK,))
            conn.commit()


def _write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)


def read_corrections(path):
    """{link: {"add": [...], "remove": [...]}} from a reserve corrections file, or {}."""
    if not path or not Path(path).exists():
        return {}
    split = lambda text: [p.strip() for p in text.split(";") if p.strip()]  # noqa: E731
    return {r["link"]: {"add": split(r["add"]), "remove": split(r["remove"])} for r in read_rows(path)}


def write_reserve(problemset_path, patterns_path, out_path, unmapped_path=None, corrections_path=None,
                  atcoder_path=None, projecteuler_path=None, security_unmapped_path=None):
    """Write the reserve file, and optionally the unmapped list, from a saved
    `problemset.problems` response and, if given, the AtCoder and Project Euler reserve
    source files. Security challenges with no level (CryptoHack's CTF Archive, R-64) are
    copied from their own file to the end of the unmapped list. Returns (reserve rows,
    unmapped rows)."""
    data = json.loads(Path(problemset_path).read_text(encoding="utf-8"))
    if data.get("status") != "OK":
        raise click.ClickException("The file is not a successful problemset.problems response.")
    order = [p["name"] for p in parse_patterns(read_rows(patterns_path), Path(patterns_path).name)]
    atcoder = read_rows(atcoder_path) if atcoder_path and Path(atcoder_path).exists() else []
    euler = read_rows(projecteuler_path) if projecteuler_path and Path(projecteuler_path).exists() else []
    rows = reserve_rows(data["result"], order, read_corrections(corrections_path),
                        atcoder_rows(atcoder, order) + projecteuler_rows(euler, order))
    _write_csv(out_path, HEADER, rows)
    unmapped = unmapped_rows(data["result"], order) + atcoder_unmapped(atcoder) + projecteuler_unmapped(euler)
    if security_unmapped_path and Path(security_unmapped_path).exists():
        unmapped += [{k: r[k] for k in UNMAPPED_HEADER} for r in read_rows(security_unmapped_path)]
    if unmapped_path:
        _write_csv(unmapped_path, UNMAPPED_HEADER, unmapped)
    return len(rows), len(unmapped)


def find_unmapped(path, link=None, title=None):
    """The unmapped reserve problem with this link, or the only one with this
    title (ignoring case), as a dict; None if there is none or no file."""
    if not path or not Path(path).exists():
        return None
    rows = read_rows(path)
    if link:
        return next((r for r in rows if r["link"] == link), None)
    if title:
        matches = [r for r in rows if r["title"].lower() == title.lower()]
        return matches[0] if len(matches) == 1 else None
    return None


@click.command("build-reserve")
@click.argument("problemset", type=click.Path(exists=True, dir_okay=False))
def build_reserve_command(problemset):
    """Build data/reserve.csv and data/reserve_unmapped.csv from a saved
    Codeforces problemset.problems response, plus data/atcoder_reserve_source.csv
    (AtCoder problems tagged from their editorials) and data/projecteuler_reserve_source.csv
    (Project Euler problems tagged from their statements) and data/security_unmapped.csv
    (security challenges with no level) if they exist.

    Download it yourself first, for example with
    curl -o problemset.json https://codeforces.com/api/problemset.problems
    """
    count, unmapped = write_reserve(problemset, DATA_DIR / "patterns.csv", DATA_DIR / "reserve.csv",
                                    DATA_DIR / "reserve_unmapped.csv", DATA_DIR / "reserve_corrections.csv",
                                    DATA_DIR / "atcoder_reserve_source.csv",
                                    DATA_DIR / "projecteuler_reserve_source.csv",
                                    DATA_DIR / "security_unmapped.csv")
    click.echo(f"Wrote {count} problems to {DATA_DIR / 'reserve.csv'} and {unmapped} problems the reserve "
               f"cannot hold to {DATA_DIR / 'reserve_unmapped.csv'}.")


def load_resources(patterns_path, resources_path):
    """The curated pattern guides (R-59) as {pattern name: [guide, ...]}. They are the same for
    every user and never change while the app runs, so they are read once at start and kept in
    memory rather than stored per user. With no file (as before build-resources first runs),
    there are none. Raises DataFileError if the file is invalid."""
    if not resources_path or not Path(resources_path).exists():
        return {}
    categories = {p["name"]: p["category"] for p in parse_patterns(read_rows(patterns_path), Path(patterns_path).name)}
    return guides.by_pattern(guides.parse_resources(read_rows(resources_path), categories, Path(resources_path).name))


@click.command("build-resources")
def build_resources_command():
    """Write data/resources.csv from docs/resources.md, the reviewed list of pattern guides (R-59)."""
    try:
        rows = guides.from_markdown(RESOURCES_DOC.read_text(encoding="utf-8"))
    except ValueError as error:
        raise click.ClickException(str(error))
    _write_csv(DATA_DIR / "resources.csv", guides.HEADER, rows)
    load_resources(DATA_DIR / "patterns.csv", DATA_DIR / "resources.csv")  # Stops on an invalid list.
    click.echo(f"Wrote {len(rows)} guides to {DATA_DIR / 'resources.csv'}.")


def load_companies(patterns_path, companies_path):
    """The company presets (R-60) as `core.companies.parse_companies` returns them. Like the
    guides, they are the same for every user, so they are read once at start and kept in
    memory. With no file there are none. Raises DataFileError if the file is invalid."""
    if not companies_path or not Path(companies_path).exists():
        return {}
    categories = {p["name"]: p["category"] for p in parse_patterns(read_rows(patterns_path), Path(patterns_path).name)}
    return presets.parse_companies(read_rows(companies_path), categories, Path(companies_path).name)


def write_companies(snapshot_dir, snapshot, patterns_path, catalog_path, out_path, doc_path):
    """Write companies.csv and docs/companies.md from a local copy of the company-tag snapshot,
    one folder per company holding its all-time list, "5. All.csv". Returns the number of
    companies written."""
    patterns = parse_patterns(read_rows(patterns_path), Path(patterns_path).name)
    categories = {p["name"]: p["category"] for p in patterns}
    order = [p["name"] for p in patterns]
    problems = parse_catalog(read_rows(catalog_path), categories, Path(catalog_path).name)
    catalog_patterns = {presets.link_key(p["link"]): p["patterns"] for p in problems}
    lists = {}
    for folder in sorted(Path(snapshot_dir).iterdir()):
        all_time = folder / "5. All.csv"
        if folder.is_dir() and all_time.exists():
            lists[folder.name] = read_rows(all_time)
    if not lists:
        raise click.ClickException(f'No company folders with a "5. All.csv" in {snapshot_dir}.')
    try:
        rows = presets.build_rows(lists, catalog_patterns, order, snapshot)
    except ValueError as error:
        raise click.ClickException(str(error))
    known = set(presets.SPECIFIC) | set(presets.GENERIC) | presets.TRAVERSAL
    unmapped = {}
    for name, company_rows in lists.items():
        if len(company_rows) < c.COMPANY_MIN_PROBLEMS:
            continue
        for row in company_rows:
            for topic in (t.strip() for t in (row.get("Topics") or "").split(",")):
                if topic and topic not in known:
                    unmapped[topic] = unmapped.get(topic, 0) + 1
    _write_csv(out_path, presets.HEADER, rows)
    companies = load_companies(patterns_path, out_path)  # Stops on an invalid file.
    Path(doc_path).write_text(presets.to_markdown(companies, categories, order, unmapped), encoding="utf-8")
    return len(companies)


@click.command("build-companies")
@click.argument("snapshot_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--snapshot", required=True, help="The snapshot's date, YYYY-MM-DD.")
def build_companies_command(snapshot_dir, snapshot):
    """Write data/companies.csv and docs/companies.md, the company presets (R-60), from a local
    copy of a company-tag snapshot. It makes no requests: download the snapshot yourself first,
    for example with git clone https://github.com/liquidslr/leetcode-company-wise-problems
    """
    try:
        if date.fromisoformat(snapshot).isoformat() != snapshot:
            raise ValueError
    except ValueError:
        raise click.BadParameter("Give the date as YYYY-MM-DD.", param_hint="--snapshot")
    count = write_companies(snapshot_dir, snapshot, DATA_DIR / "patterns.csv", DATA_DIR / "catalog.csv",
                            DATA_DIR / "companies.csv", COMPANIES_DOC)
    click.echo(f"Wrote {count} companies to {DATA_DIR / 'companies.csv'} and {COMPANIES_DOC}.")


def init_app(app):
    conn = open_db(app.config)
    try:
        load_if_changed(conn, app.config["PATTERNS_PATH"], app.config["CATALOG_PATH"], app.config.get("RESERVE_PATH"))
    finally:
        conn.close()
    app.extensions["pattern_guides"] = load_resources(app.config["PATTERNS_PATH"], app.config["RESOURCES_PATH"])
    app.extensions["company_presets"] = load_companies(app.config["PATTERNS_PATH"], app.config.get("COMPANIES_PATH"))
    app.cli.add_command(build_reserve_command)
    app.cli.add_command(build_resources_command)
    app.cli.add_command(build_companies_command)

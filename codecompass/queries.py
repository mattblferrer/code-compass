"""Database reads and writes used by the routes."""
import json

from .core import constants as c
from .core.dates import undo_cutoff
from .core.problem_refs import COLDWELL_PREFIX, coldwell_link, coldwell_number, is_coldwell_link

# The app_meta key of the catalog's version: a random value replaced each time the catalog or
# reserve changes, so a version seen before means the same catalog and reserve rows (state.py
# keeps them between requests under it).
CATALOG_VERSION = "catalog_version"


def patterns(conn):
    return conn.execute("SELECT id, name, category, tier, description FROM patterns ORDER BY list_position").fetchall()


PICKER_COLUMNS = "id, title, source, difficulty, link, catalog_position, reserve_position, is_custom"

# Catalog first, then custom problems, then the reserve, then problems kept only for their attempts.
PICKER_ORDER = """CASE WHEN catalog_position IS NOT NULL THEN 0 WHEN is_custom = 1 THEN 1
                       WHEN reserve_position IS NOT NULL THEN 2 ELSE 3 END,
                  coalesce(catalog_position, reserve_position, id)"""


def problems_titled(conn, title):
    """Problems whose title matches, ignoring case."""
    return conn.execute(
        f"SELECT {PICKER_COLUMNS} FROM problems WHERE lower(title) = lower(?) ORDER BY {PICKER_ORDER}", (title,)
    ).fetchall()


def problems_titled_prefix(conn, text):
    """Problems whose title starts `text`, for matching a label like "Title (Source)"."""
    return conn.execute(
        f"""SELECT {PICKER_COLUMNS} FROM problems
            WHERE substr(lower(?), 1, length(title)) = lower(title) ORDER BY {PICKER_ORDER}""",
        (text,),
    ).fetchall()


def search_problems(conn, text, limit):
    """Problems whose title contains `text`: the exact title first, then titles starting with it."""
    pattern = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return conn.execute(
        f"""SELECT {PICKER_COLUMNS} FROM problems WHERE title LIKE ? ESCAPE '\\'
            ORDER BY lower(title) != lower(?), substr(lower(title), 1, length(?)) != lower(?), {PICKER_ORDER}
            LIMIT ?""",
        (pattern, text, text, text, limit),
    ).fetchall()


def picker_row(conn, problem_id):
    return conn.execute(f"SELECT {PICKER_COLUMNS} FROM problems WHERE id = ?", (problem_id,)).fetchone()


def get_problem(conn, problem_id):
    return conn.execute("SELECT * FROM problems WHERE id = ?", (problem_id,)).fetchone()


# In hosted mode an account's custom problem and a catalog problem added later can share a
# link (local mode merges them). The account's own problem, which its attempts use, is the one meant.
PREFER_OWN = "ORDER BY is_custom DESC, id LIMIT 1"


def problem_by_link(conn, link):
    row = conn.execute(f"SELECT * FROM problems WHERE link = ? {PREFER_OWN}", (link,)).fetchone()
    if row or not is_coldwell_link(link):
        return row
    # A Coldwell puzzle has one page whose name may carry a title after its number, such as
    # eightynineWarmCoffee, so a link built from the number or typed in another case finds
    # the puzzle with the same number.
    number = coldwell_number(link[len(COLDWELL_PREFIX):-4])
    rows = conn.execute("SELECT * FROM problems WHERE link LIKE ? ORDER BY is_custom DESC, id",
                        (coldwell_link("%"),)).fetchall()
    return next((r for r in rows if number and coldwell_number(r["link"][len(COLDWELL_PREFIX):-4]) == number), None)


def problem_patterns(conn, problem_id):
    return [
        row["name"] for row in conn.execute(
            """SELECT pt.name FROM problem_patterns pp JOIN patterns pt ON pt.id = pp.pattern_id
               WHERE pp.problem_id = ? ORDER BY pt.list_position""",
            (problem_id,),
        )
    ]


def add_custom_problem(conn, values):
    with conn:
        problem_id = conn.execute(
            "INSERT INTO problems (title, link, difficulty, rating, source, is_custom) VALUES (?, ?, ?, ?, 'custom', 1)",
            (values["title"], values["link"], values["difficulty"], values.get("rating")),
        ).lastrowid
        conn.executemany(
            "INSERT INTO problem_patterns (problem_id, pattern_id) SELECT ?, id FROM patterns WHERE name = ?",
            [(problem_id, name) for name in values["patterns"]],
        )
    return problem_id


def patterns_by_problem(conn, problem_ids):
    """{problem_id: [pattern names in list order]} for many problems, a chunk of ids per query."""
    out = {}
    for chunk in _chunks(problem_ids):
        rows = conn.execute(
            f"""SELECT pp.problem_id, pt.name FROM problem_patterns pp JOIN patterns pt ON pt.id = pp.pattern_id
                WHERE pp.problem_id IN ({", ".join("?" * len(chunk))}) ORDER BY pt.list_position""", chunk)
        for row in rows:
            out.setdefault(row["problem_id"], []).append(row["name"])
    return out


def unused_hint(conn, problem_id):
    return conn.execute(
        "SELECT 1 FROM hint_reveals WHERE problem_id = ? AND used = 0 LIMIT 1", (problem_id,)
    ).fetchone() is not None


def add_attempt(conn, values, entry_method="manual"):
    with conn:
        attempt_id = conn.execute(
            """INSERT INTO attempts (problem_id, date, outcome, time_seconds, notes, entry_method, review_of_problem_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (values["problem_id"], values["date"], values["outcome"], values["time_seconds"],
             values["notes"], entry_method, values.get("review_of_problem_id")),
        ).lastrowid
        conn.execute("UPDATE hint_reveals SET used = 1 WHERE problem_id = ? AND used = 0", (values["problem_id"],))
    return attempt_id


def get_attempt(conn, attempt_id):
    return conn.execute(
        """SELECT a.*, p.title, p.source FROM attempts a JOIN problems p ON p.id = a.problem_id
           WHERE a.id = ?""",
        (attempt_id,),
    ).fetchone()


def update_attempt(conn, attempt_id, values):
    with conn:
        conn.execute(
            """UPDATE attempts SET problem_id = ?, date = ?, outcome = ?, time_seconds = ?, notes = ?,
                   review_of_problem_id = ? WHERE id = ?""",
            (values["problem_id"], values["date"], values["outcome"], values["time_seconds"],
             values["notes"], values.get("review_of_problem_id"), attempt_id),
        )


def delete_attempt(conn, attempt_id, today):
    """Delete an attempt, keeping a copy so it can be restored. Returns the copy's id."""
    row = dict(conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone())
    with conn:
        conn.execute("DELETE FROM attempts WHERE id = ?", (attempt_id,))
        return _keep_deleted(conn, "attempt", row, today)


def attempts_for_problem(conn, problem_id):
    """Oldest first, in logged order (R-06)."""
    return conn.execute(
        "SELECT * FROM attempts WHERE problem_id = ? ORDER BY date, id", (problem_id,)
    ).fetchall()


def recent_attempts(conn, limit=50, until=None):
    """The latest attempts, newest first; with `until`, the latest on or before that date.
    A limit of None lists them all."""
    return conn.execute(
        """SELECT a.*, p.title, p.source, p.link, p.difficulty FROM attempts a JOIN problems p ON p.id = a.problem_id
           WHERE ? IS NULL OR a.date <= ?
           ORDER BY a.date DESC, a.id DESC""" + (" LIMIT ?" if limit is not None else ""),
        (until, until) + ((limit,) if limit is not None else ()),
    ).fetchall()


def read_settings(conn):
    """Saved settings as {"settings": {key: value}, "preferences": {pattern: pref}, "hidden": {(site, kind)}}.

    Settings that were never saved are missing; the caller supplies defaults.
    """
    return {
        "settings": {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings")},
        "preferences": {r["name"]: r["preference"] for r in conn.execute(
            "SELECT pt.name, pp.preference FROM pattern_preferences pp JOIN patterns pt ON pt.id = pp.pattern_id"
        )},
        "hidden": {(r["site"], r["category"]) for r in conn.execute("SELECT site, category FROM hidden_sites")},
    }


DEFAULT_SETTINGS = {"starting_difficulty": "easy", "advanced_on": "0", "quant_on": "0", "security_on": "0", "very_hard_on": "0", "reviews_on": "1",
                    "weekly_goal": "0", "hide_details": "0"}


def current_settings(conn):
    """Saved settings over the defaults, with "preferences" ({pattern: "target" or "mastered"})
    and "hidden" ({(site, kind)}). The settings page and Snapshot both read them here."""
    saved = read_settings(conn)
    return {**DEFAULT_SETTINGS, **saved["settings"], "preferences": saved["preferences"], "hidden": saved["hidden"]}


def save_settings(conn, values):
    """Replace all settings, pattern preferences, and hidden sites in one transaction (R-13, R-32,
    R-36, R-41). A setting missing from `values` is saved at its default."""
    pattern_ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM patterns")}
    with conn:
        for key, default in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, values.get(key, default)),
            )
        conn.execute("DELETE FROM pattern_preferences")
        conn.executemany(
            "INSERT INTO pattern_preferences (pattern_id, preference) VALUES (?, ?)",
            [(pattern_ids[name], pref) for name, pref in values["preferences"].items()],
        )
        conn.execute("DELETE FROM hidden_sites")
        conn.executemany("INSERT INTO hidden_sites (site, category) VALUES (?, ?)", sorted(values["hidden"]))


def solved_problems(conn):
    """Problems with an attempt solved in any way: alone, with hints, or after the solution
    (R-61), as `core.reasons.is_solved` decides for one problem."""
    return {r["problem_id"] for r in conn.execute(
        "SELECT DISTINCT problem_id FROM attempts WHERE outcome != ?", (c.NOT_SOLVED,))}


def interviews(conn):
    """All interviews, soonest first, each with its pattern names in pattern-list order."""
    rows = [dict(r) for r in conn.execute("SELECT * FROM interviews ORDER BY date, id")]
    for row in rows:
        row["patterns"] = [r["name"] for r in conn.execute(
            """SELECT pt.name FROM interview_patterns ip JOIN patterns pt ON pt.id = ip.pattern_id
               WHERE ip.interview_id = ? ORDER BY pt.list_position""",
            (row["id"],),
        )]
    return rows


def get_interview(conn, interview_id):
    return next((i for i in interviews(conn) if i["id"] == interview_id), None)


def save_interview(conn, values, interview_id=None):
    """Add an interview, or replace one when `interview_id` is given. Returns its id."""
    pattern_ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM patterns")}
    with conn:
        if interview_id is None:
            interview_id = conn.execute(
                "INSERT INTO interviews (company, date, target_difficulty, daily_target) VALUES (?, ?, ?, ?)",
                (values["company"], values["date"], values["target_difficulty"], values.get("daily_target")),
            ).lastrowid
        else:
            conn.execute("UPDATE interviews SET company = ?, date = ?, target_difficulty = ?, daily_target = ? WHERE id = ?",
                         (values["company"], values["date"], values["target_difficulty"], values.get("daily_target"),
                          interview_id))
            conn.execute("DELETE FROM interview_patterns WHERE interview_id = ?", (interview_id,))
        conn.executemany("INSERT INTO interview_patterns (interview_id, pattern_id) VALUES (?, ?)",
                         [(interview_id, pattern_ids[name]) for name in values["patterns"]])
    return interview_id


def delete_interview(conn, interview_id, today):
    """Delete an interview, keeping a copy so it can be restored. Returns the copy's id."""
    row = get_interview(conn, interview_id)
    with conn:
        conn.execute("DELETE FROM interview_patterns WHERE interview_id = ?", (interview_id,))
        conn.execute("DELETE FROM interviews WHERE id = ?", (interview_id,))
        return _keep_deleted(conn, "interview", row, today)


def _keep_deleted(conn, kind, payload, today):
    """Store a deleted row, and drop copies older than c.UNDO_DAYS. Runs inside the caller's transaction."""
    cutoff = undo_cutoff(today)
    conn.execute("DELETE FROM deleted_items WHERE date < ?", (cutoff,))
    return conn.execute("INSERT INTO deleted_items (kind, payload, date) VALUES (?, ?, ?)",
                        (kind, json.dumps(payload), today)).lastrowid


def restore_deleted(conn, item_id, today):
    """Put a deleted attempt or interview back, under its old id when that id is still free.

    Returns (kind, restored row); ("missing_problem", row) when the attempt's problem is no
    longer in the database (a catalog or reserve reload can remove a problem left with no
    attempts); or None if the copy is gone, was already restored, or is older than c.UNDO_DAYS.
    """
    item = conn.execute("SELECT * FROM deleted_items WHERE id = ?", (item_id,)).fetchone()
    if item is None:
        return None
    cutoff = undo_cutoff(today)
    if item["date"] < cutoff:
        with conn:
            conn.execute("DELETE FROM deleted_items WHERE id = ?", (item_id,))
        return None
    row = json.loads(item["payload"])
    if item["kind"] == "attempt":
        if not get_problem(conn, row["problem_id"]):
            return "missing_problem", row
        if row.get("review_of_problem_id") and not get_problem(conn, row["review_of_problem_id"]):
            row["review_of_problem_id"] = None  # The review it completed is gone; the attempt still counts.
    with conn:
        if item["kind"] == "attempt":
            taken = conn.execute("SELECT 1 FROM attempts WHERE id = ?", (row["id"],)).fetchone()
            values = {k: v for k, v in row.items() if not (k == "id" and taken)}
            columns = ", ".join(values)
            new_id = conn.execute(f"INSERT INTO attempts ({columns}) VALUES ({', '.join('?' * len(values))})",
                                  tuple(values.values())).lastrowid
            row["id"] = row["id"] if not taken else new_id
        else:
            taken = conn.execute("SELECT 1 FROM interviews WHERE id = ?", (row["id"],)).fetchone()
            if taken:
                new_id = conn.execute(
                    "INSERT INTO interviews (company, date, target_difficulty, daily_target) VALUES (?, ?, ?, ?)",
                    (row["company"], row["date"], row["target_difficulty"], row.get("daily_target"))).lastrowid
            else:
                new_id = conn.execute(
                    "INSERT INTO interviews (id, company, date, target_difficulty, daily_target) VALUES (?, ?, ?, ?, ?)",
                    (row["id"], row["company"], row["date"], row["target_difficulty"], row.get("daily_target"))).lastrowid
            pattern_ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM patterns")}
            conn.executemany("INSERT INTO interview_patterns (interview_id, pattern_id) VALUES (?, ?)",
                             [(new_id, pattern_ids[n]) for n in row["patterns"] if n in pattern_ids])
            row["id"] = new_id
        conn.execute("DELETE FROM deleted_items WHERE id = ?", (item_id,))
    return item["kind"], row


def all_attempts(conn):
    """Every attempt in logged order (R-19)."""
    return [dict(r) for r in conn.execute("SELECT * FROM attempts ORDER BY id")]


def _chunks(items, size=500):
    """Slices of `items` small enough for one SQL IN (...) list."""
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _with_patterns(conn, rows):
    result = {r["id"]: {**dict(r), "patterns": []} for r in rows}
    for chunk in _chunks(result):
        for r in conn.execute(
            f"""SELECT pp.problem_id, pt.name FROM problem_patterns pp JOIN patterns pt ON pt.id = pp.pattern_id
                WHERE pp.problem_id IN ({', '.join('?' * len(chunk))}) ORDER BY pt.list_position""",
            chunk,
        ):
            result[r["problem_id"]]["patterns"].append(r["name"])
    return result


PROBLEM_FIELDS = "id, title, link, difficulty, rating"


def problems_by_id(conn, ids):
    """{id: {title, link, difficulty, rating, patterns}} for the given ids only."""
    rows = []
    for chunk in _chunks(set(ids)):
        rows += conn.execute(f"SELECT {PROBLEM_FIELDS} FROM problems WHERE id IN ({', '.join('?' * len(chunk))})",
                             chunk).fetchall()
    return _with_patterns(conn, rows)


def problems_matching(conn, links, titles):
    """Problems whose link is in `links` or whose lower-case title is in `titles`, as problems_by_id
    gives them. CSV import needs only these, not the whole catalog and reserve."""
    rows = {}
    for column, values in (("link", links), ("lower(title)", titles)):
        for chunk in _chunks(set(values)):
            for r in conn.execute(
                f"""SELECT {PROBLEM_FIELDS}, is_custom FROM problems
                    WHERE {column} IN ({', '.join('?' * len(chunk))})""", chunk
            ):
                rows[r["id"]] = r
    # In hosted mode a custom problem and a catalog problem added later can share a link (local
    # mode merges them). The account's own problem, which its attempts use, is the one meant,
    # so the shared one is left out, whichever of the two the file's link or title found.
    shared_links = {r["link"] for r in rows.values() if not r["is_custom"] and r["link"]}
    for chunk in _chunks(shared_links):
        for r in conn.execute(
            f"""SELECT {PROBLEM_FIELDS}, is_custom FROM problems
                WHERE is_custom = 1 AND link IN ({', '.join('?' * len(chunk))})""", chunk
        ):
            rows[r["id"]] = r
    own = {r["link"] for r in rows.values() if r["is_custom"] and r["link"]}
    kept = [{k: r[k] for k in r.keys() if k != "is_custom"} for r in rows.values()
            if r["is_custom"] or r["link"] not in own]
    return _with_patterns(conn, kept)


def apply_import(conn, plan):
    """Create the planned custom problems and add the planned attempts, all in one transaction (R-19)."""
    ids = {}
    with conn:
        for p in plan["new_problems"]:
            ids[p["key"]] = conn.execute(
                "INSERT INTO problems (title, link, difficulty, rating, source, is_custom) VALUES (?, ?, ?, ?, 'custom', 1)",
                (p["title"], p["link"], p["difficulty"], p.get("rating")),
            ).lastrowid
            conn.executemany(
                "INSERT INTO problem_patterns (problem_id, pattern_id) SELECT ?, id FROM patterns WHERE name = ?",
                [(ids[p["key"]], name) for name in p["patterns"]],
            )
        conn.executemany(
            """INSERT INTO attempts (problem_id, date, outcome, time_seconds, notes, entry_method, review_of_problem_id)
               VALUES (?, ?, ?, ?, ?, 'csv', ?)""",
            [(ids.get(a["problem"], a["problem"]), a["date"], a["outcome"], a["time_seconds"], a["notes"],
              ids.get(a["review_of"], a["review_of"])) for a in plan["attempts"]],
        )
        # As when logging, an attempt uses up a revealed hint on its problem (R-27).
        conn.executemany("UPDATE hint_reveals SET used = 1 WHERE problem_id = ? AND used = 0",
                         [(a["problem"],) for a in plan["attempts"] if a["problem"] not in ids])


def unused_hints(conn):
    """Problems with a revealed beginner hint not yet used by an attempt (R-27)."""
    return {row["problem_id"] for row in conn.execute("SELECT DISTINCT problem_id FROM hint_reveals WHERE used = 0")}


# --- Problem notes and links (R-45) ---

def note_for(conn, problem_id):
    row = conn.execute("SELECT note FROM problem_notes WHERE problem_id = ?", (problem_id,)).fetchone()
    return row["note"] if row else ""


def save_note(conn, problem_id, note, today):
    """Keep the note, or remove it when it is empty."""
    with conn:
        if note:
            conn.execute("""INSERT INTO problem_notes (problem_id, note, updated) VALUES (?, ?, ?)
                            ON CONFLICT (problem_id) DO UPDATE SET note = excluded.note, updated = excluded.updated""",
                         (problem_id, note, today))
        else:
            conn.execute("DELETE FROM problem_notes WHERE problem_id = ?", (problem_id,))


def links_for(conn, problem_id):
    return conn.execute("SELECT id, url, label FROM problem_links WHERE problem_id = ? ORDER BY id",
                        (problem_id,)).fetchall()


def add_link(conn, problem_id, values):
    with conn:
        conn.execute("INSERT INTO problem_links (problem_id, url, label) VALUES (?, ?, ?)",
                     (problem_id, values["url"], values["label"]))


def delete_link(conn, problem_id, link_id):
    with conn:
        return conn.execute("DELETE FROM problem_links WHERE id = ? AND problem_id = ?",
                            (link_id, problem_id)).rowcount


# --- Pattern links (R-59) ---

def pattern_id(conn, name):
    row = conn.execute("SELECT id FROM patterns WHERE name = ?", (name,)).fetchone()
    return row["id"] if row else None


def pattern_links_for(conn, pattern_id):
    return conn.execute("SELECT id, url, label FROM pattern_links WHERE pattern_id = ? ORDER BY id",
                        (pattern_id,)).fetchall()


def add_pattern_link(conn, pattern_id, values):
    with conn:
        conn.execute("INSERT INTO pattern_links (pattern_id, url, label) VALUES (?, ?, ?)",
                     (pattern_id, values["url"], values["label"]))


def delete_pattern_link(conn, pattern_id, link_id):
    with conn:
        return conn.execute("DELETE FROM pattern_links WHERE id = ? AND pattern_id = ?",
                            (link_id, pattern_id)).rowcount


def search_notes(conn, text, limit):
    """Problems whose note contains `text`, for the log form's search after title matches."""
    pattern = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return conn.execute(
        f"""SELECT {PICKER_COLUMNS} FROM problems JOIN problem_notes ON problem_notes.problem_id = problems.id
            WHERE problem_notes.note LIKE ? ESCAPE '\\' ORDER BY {PICKER_ORDER} LIMIT ?""",
        (pattern, limit),
    ).fetchall()


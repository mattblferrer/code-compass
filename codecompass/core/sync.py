"""Read sync responses into submission items and rating history (R-33, R-34).

Plain functions on plain data. codecompass/remote.py fetches; codecompass/sync.py
stores. Times are Unix seconds here; the caller turns them into the user's
local dates, since only the route layer reads the clock and time zone. CryptoHack
gives only the day of each solve, so its items carry that date instead.
"""
from datetime import datetime, timezone

from . import constants as c
from .codeforces_tags import patterns_for
from .levels import atcoder_level, codeforces_level, cryptohack_level
from .problem_refs import atcoder_link, codeforces_link, leetcode_link

SITES = {"codeforces": "Codeforces", "atcoder": "AtCoder", "leetcode": "LeetCode", "cryptohack": "CryptoHack"}
# Each site's public profile page, linked from the profile page; CodeCompass never fetches these.
PROFILE_URLS = {"codeforces": "https://codeforces.com/profile/{}", "atcoder": "https://atcoder.jp/users/{}",
                "leetcode": "https://leetcode.com/u/{}/", "cryptohack": "https://cryptohack.org/user/{}/"}
# CryptoHack's categories as its API names them, and the part of their page's link that
# CodeCompass stores (docs/data_model.md). The CTF Archive's challenges show no points.
CRYPTOHACK_CATEGORIES = {
    "introduction": "introduction", "general": "general", "mathematics": "maths", "symmetric ciphers": "aes",
    "rsa": "rsa", "diffie-hellman": "diffie-hellman", "elliptic curves": "ecc", "hash functions": "hashes",
    "isogenies": "isogenies", "lattices": "post-quantum", "zkps": "zkp", "misc": "misc",
    "crypto on the web": "web", "ctf archive": "ctf-archive",
}
CRYPTOHACK_UNRATED = "ctf-archive"
# The stand-in link of a CryptoHack solve that matches no problem, such as a challenge added
# after the catalog was built. It is never shown as a link, and confirming the item adds a
# custom problem with no link (docs/rules.md).
CRYPTOHACK_UNMATCHED = "cryptohack:"
LEETCODE_NOTICE = ("LeetCode data comes from an undocumented source, so it may be incomplete, "
                   "out of date, or stop working.")


def sync_since(last_synced, now):
    """Unix seconds to sync from: the whole history (0) on a first sync, else the previous sync less the overlap."""
    if last_synced is None:
        return 0
    return last_synced - c.SYNC_OVERLAP_HOURS * 3600


def sync_fraction(site, since, now, oldest, newest):
    """How far a site's sync has read, from 0 to 1, or None when that cannot be told yet.

    Codeforces lists submissions newest first back to `since`, so on a first sync
    (since 0) the end is unknown. AtCoder Problems lists them oldest first from
    `since`, or from the first submission on a first sync, up to now. LeetCode and
    CryptoHack are one request each. `oldest` and `newest` are the times of the submissions read so far.
    """
    if oldest is None or newest is None:
        return None
    if site == "codeforces":
        if not since or now <= since:
            return None
        return min(1.0, max(0.0, (now - oldest) / (now - since)))
    if site == "atcoder":
        start = since or oldest
        if now <= start:
            return 1.0
        return min(1.0, max(0.0, (newest - start) / (now - start)))
    return None


def outcome_choices(accepted):
    """Outcomes offered for a synced item (R-33): "not solved" only without an accepted submission."""
    if accepted:
        return (c.SOLVED_ALONE, c.SOLVED_WITH_HINTS, c.SOLVED_AFTER_SOLUTION)
    return c.OUTCOMES


def codeforces_submissions(result, since):
    """Submissions from a user.status result at or after `since`, newest first, skipping gym contests."""
    out = []
    for s in result:
        p = s.get("problem", {})
        contest = p.get("contestId")
        if s.get("creationTimeSeconds", 0) < since or contest is None or contest >= 100000:
            continue
        out.append({
            "link": codeforces_link(contest, p["index"]),
            "title": p.get("name", "").strip(),
            "time": s["creationTimeSeconds"],
            "accepted": s.get("verdict") == "OK",
            "rating": p.get("rating"),
            "tags": p.get("tags", []),
        })
    return out


def atcoder_submissions(result, since, titles=None, estimates=None):
    """Submissions from AtCoder Problems' user/submissions at or after `since`.

    `titles` maps a task id to its title and `estimates` to its difficulty model;
    both are optional and only needed for problems not already in CodeCompass.
    """
    titles, estimates = titles or {}, estimates or {}
    out = []
    for s in result:
        if s.get("epoch_second", 0) < since:
            continue
        task = s["problem_id"]
        model = estimates.get(task) or {}
        estimate = model.get("difficulty")
        out.append({
            "link": atcoder_link(s["contest_id"], task),
            "title": titles.get(task, task),
            "time": s["epoch_second"],
            "accepted": s.get("result") == "AC",
            "rating": round(estimate) if estimate is not None and not model.get("is_experimental") else None,
            "tags": [],
        })
    return out


def leetcode_submissions(result, since):
    """Recent accepted submissions from LeetCode's recentAcSubmissionList at or after `since`."""
    out = []
    for s in result or []:
        time = int(s.get("timestamp") or 0)
        if time < since:
            continue
        out.append({"link": leetcode_link(s["titleSlug"]), "title": s["title"], "time": time,
                    "accepted": True, "rating": None, "tags": []})
    return out


def cryptohack_names(known):
    """{(category, title in lower case): link} for the CryptoHack problems in `known`, which maps
    each problem's link to its title. Its category is the part of the link before the anchor."""
    names = {}
    for link, title in known.items():
        parts = link.split("/")
        if len(parts) >= 6 and parts[2] == "cryptohack.org" and parts[3] == "challenges":
            names.setdefault((parts[4], title.strip().lower()), link)
    return names


def solve_date(text):
    """CryptoHack's "04 Dec 2026" as "2026-12-04", or None when it is not a date."""
    try:
        return datetime.strptime(text.strip(), "%d %b %Y").date().isoformat()
    except (AttributeError, ValueError):
        return None


def cryptohack_submissions(result, since, known):
    """CryptoHack's solved challenges (R-33), each an accepted item on the day it was solved.

    The response holds every solve at once, so a later sync keeps only those dated on or after
    the day of `since` (the previous sync less the overlap; 0 on a first sync). A solve is
    matched to `known` ({link: title}, the catalog and the list of problems with no level) by
    category and title, ignoring case; one that matches neither gets a stand-in link.
    """
    names = cryptohack_names(known)
    first = datetime.fromtimestamp(since, timezone.utc).date().isoformat() if since else ""
    out = []
    for s in result or []:
        day, name = solve_date(s.get("date")), (s.get("name") or "").strip()
        if day is None or not name or day < first:
            continue
        category = (s.get("category") or "").strip()
        slug = CRYPTOHACK_CATEGORIES.get(category.lower())
        link = names.get((slug, name.lower())) or f"{CRYPTOHACK_UNMATCHED}{category}/{name}"
        points = s.get("points")
        rated = isinstance(points, int) and points > 0 and slug != CRYPTOHACK_UNRATED
        time = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())
        out.append({"link": link, "title": name, "time": time, "date": day, "accepted": True,
                    "rating": points if rated else None, "tags": []})
    return out


def group_by_day(submissions, local_date):
    """Items to confirm (R-33): one per problem per local date, accepted if any submission that day was.

    A day with no accepted submission is dropped when the problem was accepted on a
    later day, so failed tries and the solve that follows them are one item, dated
    the day of the solve. Accepted submissions on different days stay separate items.
    `local_date` turns Unix seconds into a YYYY-MM-DD date in the user's time zone; a
    submission that already has its "date" (CryptoHack's) keeps it.
    """
    items = {}
    for s in submissions:
        key = (s["link"], s.get("date") or local_date(s["time"]))
        item = items.get(key)
        if item is None:
            items[key] = {**s, "date": key[1]}
        else:
            item["accepted"] = item["accepted"] or s["accepted"]
    last_solved = {}
    for item in items.values():
        if item["accepted"]:
            last_solved[item["link"]] = max(last_solved.get(item["link"], ""), item["date"])
    kept = [i for i in items.values() if i["accepted"] or last_solved.get(i["link"], "") <= i["date"]]
    return sorted(kept, key=lambda i: (i["date"], i["link"]))


def codeforces_ratings(result):
    return [{"contest": r["contestName"], "time": r["ratingUpdateTimeSeconds"], "rating": r["newRating"]}
            for r in result]


def atcoder_ratings(history, parse_time):
    """Rated contests from AtCoder's history/json. `parse_time` turns its ISO times into Unix seconds."""
    return [{"contest": h.get("ContestNameEn") or h["ContestName"], "time": parse_time(h["EndTime"]),
             "rating": h["NewRating"]} for h in history if h.get("IsRated")]


def leetcode_ratings(history):
    return [{"contest": h["contest"]["title"], "time": h["contest"]["startTime"], "rating": round(h["rating"])}
            for h in history or [] if h.get("attended")]


def new_problem_details(site, item, pattern_order):
    """Difficulty and patterns for a synced problem that is not in CodeCompass yet.

    Ratings map by the documented tables, and Codeforces tags by docs/patterns.md.
    A value the site does not give is left blank for the user (R-33).
    """
    rating = item.get("rating")
    if site == "codeforces":
        difficulty = codeforces_level(rating) if rating else ""
        patterns = patterns_for(item.get("tags") or [], pattern_order)
    elif site == "atcoder":
        difficulty = atcoder_level(rating) if rating is not None else ""
        patterns = []
    elif site == "cryptohack":
        difficulty = cryptohack_level(rating) if rating else ""
        patterns = []
    else:
        difficulty, patterns = "", []
    return {"difficulty": difficulty, "patterns": patterns}


# The rating before a user's first rated contest, as each source reports it: Codeforces'
# oldRating and AtCoder's OldRating are 0 for a first contest, and LeetCode starts at 1500.
STARTING_RATING = {"codeforces": 0, "atcoder": 0, "leetcode": 1500}


def rating_changes(site, rows):
    """Rating history rows, oldest first, with the rating before each contest and the change it made.

    A sync stores the whole history, so the rating before a contest is the one after
    the previous contest. Shown only; never scored (R-34).
    """
    out, before = [], STARTING_RATING.get(site)
    for row in rows:
        change = None if before is None else row["rating"] - before
        out.append({**row, "old_rating": before, "change": change})
        before = row["rating"]
    return out


def signed(change):
    """A change with its sign, such as +162 or −87, or nothing for None."""
    if change is None:
        return ""
    return f"+{change}" if change > 0 else ("−" + str(-change) if change < 0 else "0")


def rating_change_label(row):
    """How a contest changed the rating, as in 1602 → 1764 (+162)."""
    if row.get("old_rating") is None:
        return str(row["rating"])
    return f"{row['old_rating']} → {row['rating']} ({signed(row['change'])})"


# --- Several items at once (R-33) ---
# Why a batch leaves an item listed, in the order the message gives the reasons.
SKIP_REASONS = {
    "details": "new to CodeCompass and needing a level or patterns",
    "hint": "with a revealed hint, which cannot be solved alone",
    "accepted": "with an accepted submission, which cannot be not solved",
}


def batch_outcome(action, accepted):
    """The outcome a batch action saves for an item. Auto-classify, which the user chooses,
    saves an accepted item as solved alone and any other as not solved."""
    if action == "auto":
        return c.SOLVED_ALONE if accepted else c.NOT_SOLVED
    return action


def batch_skip(outcome, accepted, hint, needs_details):
    """Why a batch leaves an item listed (a key of SKIP_REASONS), or None to save it.

    "Not solved" does not fit an accepted submission, a revealed hint rules out "solved
    alone" (R-27), and a problem new to CodeCompass needs its level and patterns first.
    """
    if outcome not in outcome_choices(accepted):
        return "accepted"
    if hint and outcome == c.SOLVED_ALONE:
        return "hint"
    if needs_details:
        return "details"
    return None


def batch_message(action, saved_as, labels):
    """What a batch did, such as "Saved 3 items: 2 as solved alone and 1 as not solved."

    `saved_as` counts the items saved with each outcome, in the order first saved;
    `labels` names each outcome.
    """
    count = sum(saved_as.values())
    noun = "item" if count == 1 else "items"
    if action == "dismiss":
        return f"Dismissed {count} {noun}."
    if action == "auto":
        return f"Saved {count} {noun}: " + " and ".join(
            f"{n} as {labels[o].lower()}" for o, n in saved_as.items()) + "."
    return f"Saved {count} {noun} as {labels[action].lower()}."


def skip_message(skipped):
    """Why items were left listed, such as "Left 2 on the list: 2 with a revealed hint, ...";
    None when none were. `skipped` counts items by reason."""
    left = sum(skipped.values())
    if not left:
        return None
    reasons = [f"{skipped[key]} {text}" for key, text in SKIP_REASONS.items() if skipped.get(key)]
    return f"Left {left} on the list: " + "; ".join(reasons) + "."


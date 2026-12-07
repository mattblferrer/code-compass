"""Turn a site and a problem ID, or a pasted link, into the problem's stored link (R-38).

Links are stored in one form per site (docs/data_model.md), so a problem can be
found by link however the user typed it. Nothing here contacts a site.
"""
import re
from urllib.parse import unquote, urlparse

SITES = {
    "leetcode": "LeetCode",
    "codeforces": "Codeforces",
    "cses": "CSES",
    "atcoder": "AtCoder",
    "hackerrank": "HackerRank",
    "projecteuler": "Project Euler",
    "openquant": "OpenQuant",
    "coldwell": "Nigel Coldwell",
}

# What the ID field expects for each site, shown next to it.
ID_HINTS = {
    "leetcode": "the name in the link, such as two-sum",
    "codeforces": "contest and letter, such as 1520A",
    "cses": "the task number, such as 1068",
    "atcoder": "the task ID, such as abc300_a",
    "hackerrank": "the name in the link, such as sock-merchant",
    "projecteuler": "the problem number, such as 1",
    "openquant": "the name in the link, such as even-before-odd",
    "coldwell": "the puzzle number, such as 88, or the page name, such as eightyeight",
}

# A whole number in ASCII digits, short enough for a database integer. str.isdigit() also
# passes digits such as "²" that int() refuses, so every number from a form or link uses this.
_WHOLE = re.compile(r"[0-9]{1,18}")


def is_whole(text):
    return bool(_WHOLE.fullmatch(text))


_CF_ID = re.compile(r"^(\d+)\s*[/_\- ]?\s*([A-Za-z]\d?)$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# OpenQuant's question names can hold an apostrophe, such as deconstructed-rubik's-cube.
_OPENQUANT_SLUG = re.compile(r"^[a-z0-9]+(?:[-'][a-z0-9]+)*$")
_ATCODER_TASK = re.compile(r"^([a-z0-9_]+)_([a-z0-9]+)$")


def codeforces_link(contest, index):
    return f"https://codeforces.com/problemset/problem/{int(contest)}/{index.upper()}"


def cses_link(task):
    return f"https://cses.fi/problemset/task/{int(task)}"


def leetcode_link(slug):
    return f"https://leetcode.com/problems/{slug}/"


def hackerrank_link(slug):
    return f"https://www.hackerrank.com/challenges/{slug}/problem"


def projecteuler_link(number):
    return f"https://projecteuler.net/problem={int(number)}"


def openquant_link(slug):
    return f"https://openquant.co/questions/{slug}"


COLDWELL_PREFIX = "https://puzzles.nigelcoldwell.co.uk/"


def coldwell_link(page):
    return f"{COLDWELL_PREFIX}{page}.htm"


# Nigel Coldwell's puzzle pages are named by the puzzle's number in words, such as
# "eightyeight", sometimes with a name after it, such as "eightynineWarmCoffee". Hint pages
# end in "hint" and are not puzzles. Case is ignored, as on the site's own server.
_ONES = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_COLDWELL_PAGE = re.compile(r"^[A-Za-z]+$")


def _number_words(number):
    if number < 20:
        return _ONES[number]
    return _TENS[number // 10] + _ONES[number % 10]


_WORD_NUMBERS = {_number_words(n): n for n in range(1, 100)}


def coldwell_number(page):
    """The puzzle number a Coldwell page name starts with, ignoring case, or None. The longest
    number word wins, so "seventeen" is 17, not 7."""
    if not _COLDWELL_PAGE.match(page or ""):
        return None
    lower = page.lower()
    found = [word for word in _WORD_NUMBERS if lower.startswith(word)]
    return _WORD_NUMBERS[max(found, key=len)] if found else None


def is_coldwell_link(link):
    return (link or "").startswith(COLDWELL_PREFIX) and link.endswith(".htm")


# Contests whose tasks can also appear in another contest under their own ID, such as
# ABC042 C, which is task arc058_a. The task ID names the contest it belongs to.
_NUMBERED_CONTEST = re.compile(r"^(abc|arc|agc)\d+$")


def atcoder_link(contest, task):
    """The stored link for an AtCoder task. A shared ABC, ARC, or AGC task is stored under
    the contest its ID names, so it has one link however it was reached."""
    home = task.rsplit("_", 1)[0]
    if _NUMBERED_CONTEST.match(home):
        contest = home
    return f"https://atcoder.jp/contests/{contest}/tasks/{task}"


def from_link(text):
    """(site, stored link) for a link to a known site, or None."""
    text = text.strip()
    if "://" not in text:
        text = "https://" + text
    try:
        url = urlparse(text)
    except ValueError:
        return None
    host = (url.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    parts = [p for p in url.path.split("/") if p]

    if host in ("codeforces.com", "mirror.codeforces.com", "m1.codeforces.com", "m2.codeforces.com", "m3.codeforces.com"):
        if len(parts) >= 4 and parts[:2] == ["problemset", "problem"] and is_whole(parts[2]):
            return "codeforces", codeforces_link(parts[2], parts[3])
        if len(parts) >= 4 and parts[0] == "contest" and is_whole(parts[1]) and parts[2] == "problem":
            return "codeforces", codeforces_link(parts[1], parts[3])
    elif host == "cses.fi":
        if len(parts) >= 3 and parts[0] == "problemset" and parts[1] in ("task", "view") and is_whole(parts[2]):
            return "cses", cses_link(parts[2])
    elif host == "leetcode.com":
        if len(parts) >= 2 and parts[0] == "problems" and _SLUG.match(parts[1].lower()):
            return "leetcode", leetcode_link(parts[1].lower())
    elif host == "atcoder.jp":
        if len(parts) >= 4 and parts[0] == "contests" and parts[2] == "tasks":
            return "atcoder", atcoder_link(parts[1].lower(), parts[3].lower())
    elif host == "hackerrank.com":
        # Practice problems only: /challenges/<slug>, with or without /problem or a query.
        if len(parts) >= 2 and parts[0] == "challenges" and _SLUG.match(parts[1].lower()):
            return "hackerrank", hackerrank_link(parts[1].lower())
    elif host == "projecteuler.net":
        # /problem=<number>; the statement-only /minimal=<number> is the same problem.
        if len(parts) == 1 and "=" in parts[0]:
            key, _, number = parts[0].partition("=")
            if key in ("problem", "minimal") and is_whole(number) and int(number) > 0:
                return "projecteuler", projecteuler_link(number)
    elif host == "openquant.co":
        slug = unquote(parts[1]).lower() if len(parts) >= 2 else ""
        if parts[:1] == ["questions"] and _OPENQUANT_SLUG.match(slug):
            return "openquant", openquant_link(slug)
    elif host == "puzzles.nigelcoldwell.co.uk":
        if len(parts) == 1 and parts[0].endswith(".htm"):
            page = parts[0][:-4]
            if coldwell_number(page) and not page.lower().endswith("hint"):
                return "coldwell", coldwell_link(page)
    return None


def short_id(link):
    """The site's own ID for a stored link, such as "Codeforces 1520A", or None."""
    found = from_link(link or "")
    if not found:
        return None
    site, stored = found
    parts = stored.rstrip("/").split("/")
    if site == "codeforces":
        return f"Codeforces {parts[-2]}{parts[-1]}"
    if site == "atcoder":
        return f"AtCoder {parts[-1]}"
    if site == "hackerrank":
        return f"HackerRank {parts[-2]}"
    if site == "projecteuler":
        return f"Project Euler {stored.rsplit('=', 1)[1]}"
    if site == "coldwell":
        return f"Nigel Coldwell {coldwell_number(parts[-1][:-4])}"
    return f"{SITES[site]} {parts[-1]}"


def from_id(site, text):
    """The stored link for a problem ID on `site`, or None if it is not in that site's form.

    A pasted link to any known site is also accepted.
    """
    text = (text or "").strip()
    if not text:
        return None
    if "/" in text and "." in text:
        found = from_link(text)
        return found[1] if found else None
    if site == "codeforces":
        match = _CF_ID.match(text)
        return codeforces_link(match.group(1), match.group(2)) if match else None
    if site == "cses":
        return cses_link(text) if is_whole(text) else None
    if site == "leetcode":
        slug = text.lower()
        return leetcode_link(slug) if _SLUG.match(slug) else None
    if site == "atcoder":
        match = _ATCODER_TASK.match(text.lower())
        return atcoder_link(match.group(1), text.lower()) if match else None
    if site == "hackerrank":
        slug = text.lower()
        return hackerrank_link(slug) if _SLUG.match(slug) else None
    if site == "projecteuler":
        return projecteuler_link(text) if is_whole(text) and int(text) > 0 else None
    if site == "openquant":
        slug = unquote(text).lower()
        return openquant_link(slug) if _OPENQUANT_SLUG.match(slug) else None
    if site == "coldwell":
        if is_whole(text) and 0 < int(text) < 100:
            return coldwell_link(_number_words(int(text)))
        page = text[:-4] if text.endswith(".htm") else text
        return coldwell_link(page) if coldwell_number(page) and not page.lower().endswith("hint") else None
    return None

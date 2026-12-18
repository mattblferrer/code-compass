"""Read the database into plain data, run the rules in core/, and save sibling suggestions.

Routes call this module; core/ never touches the database.
"""
from bisect import bisect_right

from .core import constants as c
from .core.dates import add_days, weekly_days
from .core.levels import current_level
from .core.mastery import pattern_score, score_series
from .core.plan import joined_patterns, plan_patterns, today_patterns
from .core.reasons import details_hidden, hint_eligible, is_solved, reason
from .core.recommend import REVIEW, active_interview, recommend
from .core.reviews import (activity, due_dates, is_stale, last_attempts, review_attempt_ids, schedules,
                           served_reviews, streak_days, upcoming_reviews)
from .core.siblings import choose_sibling
from .core.sites import is_hidden
from .core.streak import review_streak

from .queries import CATALOG_VERSION, DEFAULT_SETTINGS, current_settings, unused_hints  # noqa: F401 (DEFAULT_SETTINGS is used by importers)

# The kinds of problem, each with its own current level and recommendation list (R-62, R-64).
# QUANT and SECURITY are also the categories of their patterns; CODING covers core and advanced.
CODING = "coding"
QUANT = "quant"
SECURITY = "security"
PROBLEM_KINDS = (CODING, QUANT, SECURITY)


def _load_problems(conn, where="", args=()):
    """Problems with their pattern names, all of them or those matching `where` (on problems.id)."""
    problems = {r["id"]: {**dict(r), "patterns": []}
                for r in conn.execute(f"SELECT * FROM problems {where.format(column='id')}", args)}
    for r in conn.execute(
        f"""SELECT pp.problem_id, pt.name FROM problem_patterns pp JOIN patterns pt ON pt.id = pp.pattern_id
            {where.format(column='pp.problem_id')} ORDER BY pt.list_position""",
        args,
    ):
        if r["problem_id"] in problems:
            problems[r["problem_id"]]["patterns"].append(r["name"])
    return problems


# The catalog and reserve problems kept between requests: {store: (catalog version, problems)}.
_shared = {}
_SHARED_STORES = 8  # More than one app's data in a process happens only in tests.


def _shared_where(conn):
    """SQL naming the problems every request can share: those in the catalog or reserve, which
    change only when the catalog loads. In hosted mode they are also shared rows, with no owner."""
    where = "(catalog_position IS NOT NULL OR reserve_position IS NOT NULL)"
    return where + " AND owner IS NULL" if getattr(conn, "hosted", False) else where


def _shared_problems(conn):
    """The catalog and reserve problems with their patterns (about 15,000), read once per process
    and again only when the catalog's version changes. Every change to them gives a new random
    version (catalog.load; in hosted mode also a trigger), so a version seen before means the
    same rows. The dicts are shared by every request, so nothing may change them."""
    hosted = getattr(conn, "hosted", False)
    # The version is read before the rows: a load in between leaves the old version with the new
    # rows, which the next request reads again, never the new version with the old rows.
    row = conn.execute(f"SELECT value FROM {'public.' if hosted else ''}app_meta WHERE key = ?",
                       (CATALOG_VERSION,)).fetchone()
    where = f"WHERE {{column}} IN (SELECT id FROM problems WHERE {_shared_where(conn)})"
    if row is None:
        return _load_problems(conn, where)
    store = conn.url if hosted else conn.execute("PRAGMA database_list").fetchone()["file"]
    cached = _shared.get(store)
    if cached is not None and cached[0] == row["value"]:
        return cached[1]
    problems = _load_problems(conn, where)
    if len(_shared) >= _SHARED_STORES:
        _shared.clear()
    _shared[store] = (row["value"], problems)
    return problems


class Snapshot:
    """Everything the dashboard needs, calculated for one day."""

    def __init__(self, conn, today):
        self.conn = conn
        self.today = today
        self.patterns = [dict(r) for r in conn.execute(
            "SELECT name, category, tier, family, description FROM patterns ORDER BY list_position"
        )]
        self.pattern_info = {p["name"]: p for p in self.patterns}
        # Scores and due reviews need only the attempted problems. The whole catalog and
        # reserve (about 15,000 problems) loads on first use of self.problems, which only
        # recommendations and sibling choice need; saving an attempt does not.
        self._known = _load_problems(conn, "WHERE {column} IN (SELECT problem_id FROM attempts)")
        self._all_problems = None
        self.attempts = [dict(r) for r in conn.execute("SELECT * FROM attempts ORDER BY date, id")]

        self.settings = current_settings(conn)
        prefs = self.settings["preferences"]
        self.targets = {name for name, pref in prefs.items() if pref == "target"}
        self.mastered = {name for name, pref in prefs.items() if pref == "mastered"}
        self.advanced_on = self.settings["advanced_on"] == "1"
        self.quant_on = self.settings["quant_on"] == "1"
        self.security_on = self.settings["security_on"] == "1"
        self.very_hard_on = self.settings["very_hard_on"] == "1"
        # With reviews off (R-41), schedules are still kept, but no review is served or shown.
        self.reviews_on = self.settings["reviews_on"] == "1"
        self.advanced = {p["name"] for p in self.patterns if p["category"] == "advanced"}
        self.quant = {p["name"] for p in self.patterns if p["category"] == QUANT}
        self.security = {p["name"] for p in self.patterns if p["category"] == SECURITY}
        # Patterns that a setting switches on, with that setting, for each kind (R-32, R-62, R-64).
        self._switched = {CODING: (self.advanced, self.advanced_on), QUANT: (self.quant, self.quant_on),
                          SECURITY: (self.security, self.security_on)}
        self.hidden_sites = self.settings["hidden"]
        # Patterns, difficulty, and review links of unsolved problems stay hidden (R-61).
        self.hide_details = self.settings["hide_details"] == "1"
        self._revealed = None

        interviews = []
        for r in conn.execute("SELECT * FROM interviews ORDER BY date, id"):
            names = [x["name"] for x in conn.execute(
                """SELECT pt.name FROM interview_patterns ip JOIN patterns pt ON pt.id = ip.pattern_id
                   WHERE ip.interview_id = ? ORDER BY pt.list_position""",
                (r["id"],),
            )]
            interviews.append({"id": r["id"], "company": r["company"], "date": r["date"],
                               "difficulty": r["target_difficulty"], "patterns": names})
        self.interviews = interviews
        self.interview = active_interview(interviews, today)
        self.focus_patterns = set(self.interview["patterns"]) if self.interview else set()

        # Each attempt counts in full toward each of its problem's patterns.
        self.by_pattern = {p["name"]: [] for p in self.patterns}
        for a in self.attempts:
            problem = self._known[a["problem_id"]]
            for name in problem["patterns"]:
                self.by_pattern[name].append({
                    "date": a["date"], "difficulty": problem["difficulty"], "outcome": a["outcome"],
                    "attempt": a, "problem": problem,
                })
        self.counts = {name: len(rows) for name, rows in self.by_pattern.items()}
        self.scores = {}
        for name, rows in self.by_pattern.items():
            score = pattern_score(rows, self.pattern_info[name]["tier"], today)
            if score is not None:
                self.scores[name] = {"score": score, "last": rows[-1]["date"]}

        # Near an interview, new problems come from today's patterns in its prep plan (R-15, R-44).
        if self.interview:
            self.interview["plan"] = [name for kind in PROBLEM_KINDS
                                      for name in today_patterns(today, self.interview["date"],
                                                                 self.plan_patterns(self.interview["date"], kind))]

        self.schedules = schedules(self.attempts)
        self.due = due_dates(self.schedules)
        self.last_attempt = last_attempts(self.schedules)
        # Reviews of problems not attempted for a long time wait while newer ones are due (R-12).
        self.due_now = served_reviews({pid: day for pid, day in self.due.items() if day <= today},
                                      self.last_attempt, today) if self.reviews_on else {}
        self.attempted = {a["problem_id"] for a in self.attempts}
        self._tried = None
        self._review_days = None
        self.not_now = {r["problem_id"] for r in conn.execute(
            "SELECT problem_id FROM not_now WHERE date > ?", (add_days(today, -c.NOT_NOW_DAYS),)
        )}
        self._suggestions = [dict(r) for r in conn.execute("SELECT * FROM sibling_suggestions ORDER BY id")]

    @property
    def problems(self):
        """Every problem by id, loaded on first use."""
        if self._all_problems is None:
            # The catalog and reserve come from the process's copy; custom problems, and those
            # taken out of the catalog, from the database each time. The catalog is read first: a
            # catalog load between the reads then leaves a problem it takes out in both, where the
            # other order would leave it in neither (tenth code review). One it adds between them
            # is in neither, and problem() reads it when asked.
            shared = _shared_problems(self.conn)
            own = _load_problems(
                self.conn, f"WHERE {{column}} IN (SELECT id FROM problems WHERE NOT ({_shared_where(self.conn)}))")
            loaded = dict(sorted({**shared, **own}.items()))  # In id order, as before.
            loaded.update(self._known)  # Keep the dicts already handed out.
            self._all_problems = loaded
        return self._all_problems

    def tried(self):
        """Ids of attempted problems, and of every other problem with an attempted one's link. In
        hosted mode an account's custom problem and a catalog problem added later can share a link
        (local mode merges them); both are the same problem, so neither is offered as new."""
        if self._tried is None:
            links = {self._known[pid]["link"] for pid in self.attempted} - {None, ""}
            self._tried = self.attempted | {pid for pid, p in self.problems.items() if p["link"] in links}
        return self._tried

    def problem(self, problem_id):
        """One problem, without loading them all. One missing from those loaded, such as a problem
        the catalog gained while they were read, is read on its own."""
        found = self._known if self._all_problems is None else self._all_problems
        if problem_id not in found:
            loaded = _load_problems(self.conn, "WHERE {column} = ?", (problem_id,))
            self._known.update(loaded)
            if self._all_problems is not None:
                self._all_problems.update(loaded)
        return found.get(problem_id)

    # --- Patterns ---

    def active(self, name, focus=None):
        """Whether a pattern is in use: a core pattern; an advanced, quant, or security one with
        its setting on (R-32, R-62, R-64); a goal; or one of the patterns of the interview in
        focus, or of `focus` in its place."""
        focus = self.focus_patterns if focus is None else focus
        for names, switched_on in self._switched.values():
            if name in names:
                return switched_on or name in self.targets or name in focus
        return True

    def pattern_kind(self, name):
        """QUANT or SECURITY for a pattern of that category, otherwise CODING."""
        return QUANT if name in self.quant else SECURITY if name in self.security else CODING

    def kind(self, problem):
        """QUANT for a problem with any quant pattern, SECURITY for one with any security pattern,
        otherwise CODING (R-62, R-64). The catalog and the custom-problem form never give a
        problem both."""
        found = CODING
        for name in problem["patterns"]:
            if name in self.quant:
                return QUANT
            if name in self.security:
                found = SECURITY
        return found

    def shows(self, kind):
        """Whether the quant or security list is shown: its setting on, one of its patterns
        active as a goal or for an interview, or one of its reviews due (R-62, R-64)."""
        names, switched_on = self._switched[kind]
        return (switched_on or any(self.active(name) for name in names)
                or any(self.kind(self.problem(pid)) == kind for pid in self.due_now))

    def plan_patterns(self, date, kind=CODING):
        """The patterns of one kind in the prep plan shared by the interviews on `date`, weakest
        first (R-44). Each kind has its own plan, so each list keeps the interview's focus (R-62, R-64):
        the interviews' own patterns of that kind, or, only when they name no pattern at all,
        the weakest active patterns of that kind.

        Only those interviews' own patterns make an advanced pattern active here, not those
        of another interview in focus."""
        joined = joined_patterns(self.interviews, date)

        def mine(name):
            return self.pattern_kind(name) == kind

        order = [p["name"] for p in self.patterns]
        if joined and not any(mine(n) for n in joined):
            return []
        return plan_patterns([n for n in joined if mine(n)], {n: s["score"] for n, s in self.scores.items()},
                             [n for n in order if mine(n) and self.active(n, set(joined))], order, self.mastered)

    def pattern_rows(self):
        """Patterns shown on the dashboard (R-17): active ones and any with attempts."""
        rows = []
        for p in self.patterns:
            name = p["name"]
            if not (self.active(name) or self.counts[name]):
                continue
            rows.append({
                "name": name,
                "category": p["category"],
                "family": p["family"],
                "score": self.scores.get(name, {}).get("score"),
                "change": self.score_change(name),
                "attempts": self.counts[name],
                "target": name in self.targets,
                "mastered": name in self.mastered,
            })
        return rows

    def score_change(self, name, days=14):
        """Change in score since `days` ago, using the same rule, or None if either has no score."""
        if name not in self.scores:
            return None
        then = add_days(self.today, -days)
        earlier = [r for r in self.by_pattern[name] if r["date"] <= then]
        past = pattern_score(earlier, self.pattern_info[name]["tier"], then)
        if past is None:
            return None
        return round(self.scores[name]["score"] - past)

    def score_history(self, name, step_days=7):
        """The pattern's score at weekly points from its first attempt to today.

        Each point is calculated with the same rule as today's score, using only
        the attempts made by that date. Points before the third attempt have no score.
        `attempts` counts the attempts after the previous point (`since`), for the chart's details.
        """
        rows = self.by_pattern[name]
        if not rows:
            return []
        days = weekly_days(rows[0]["date"], self.today, step_days)
        dates = [r["date"] for r in rows]
        points, previous, counted = [], None, 0
        for day, score in zip(days, score_series(rows, self.pattern_info[name]["tier"], days)):
            count = bisect_right(dates, day)
            points.append({"date": day, "score": score, "attempts": count - counted, "since": previous})
            previous, counted = day, count
        return points

    def next_due(self, problem_id):
        """The problem's next review date, or None when it has none or reviews are off (R-41)."""
        return self.due.get(problem_id) if self.reviews_on else None

    def review_info(self, problem_id):
        """The problem's next review date and current interval in days, or None when it has no
        schedule of its own or reviews are off (R-12, R-41)."""
        if not self.reviews_on or problem_id not in self.schedules:
            return None
        last = self.schedules[problem_id][1][-1]
        return {"due": last["due"], "interval": last["interval"]}

    def all_score_histories(self, step_days=7):
        """Every pattern's score at the same weekly points, from the first attempt on any
        pattern to today, for the Progress page (R-48). Patterns without a score at any
        point are left out; a point before a pattern's third attempt has no score.
        """
        if not self.attempts:
            return [], {}
        days = weekly_days(self.attempts[0]["date"], self.today, step_days)
        series = {}
        for p in self.patterns:
            rows = self.by_pattern[p["name"]]
            if len(rows) < c.MIN_ATTEMPTS:
                continue
            scores = score_series(rows, p["tier"], days)
            if scores[-1] is not None:  # A score, once there, stays to the last point.
                series[p["name"]] = scores
        return days, series

    def movers(self, days=c.MOVERS_DAYS, shown=c.MOVERS_SHOWN):
        """The patterns whose scores rose and fell most over the last `days` days (R-48)."""
        changes = [(name, self.score_change(name, days)) for name in self.scores]
        changes = [(name, change) for name, change in changes if change]
        rising = sorted((x for x in changes if x[1] > 0), key=lambda x: (-x[1], x[0]))[:shown]
        falling = sorted((x for x in changes if x[1] < 0), key=lambda x: (x[1], x[0]))[:shown]
        return rising, falling

    def activity(self, days=56):
        """Daily review activity for the strip on the dashboard (R-30); practice only with reviews off."""
        return activity(self._streak_days(), [a["date"] for a in self.attempts], self.today, days)

    def level(self, kind=CODING):
        """The current level for one kind of problem, from attempts on that kind only (R-13, R-62, R-64)."""
        history = [
            {"difficulty": self._known[a["problem_id"]]["difficulty"], "outcome": a["outcome"]}
            for a in self.attempts if self.kind(self._known[a["problem_id"]]) == kind
        ]
        return current_level(history, self.settings["starting_difficulty"], self.very_hard_on)

    def streak(self):
        """The review streak (R-30), or None with reviews off (R-41)."""
        return review_streak(self._streak_days(), self.today) if self.reviews_on else None

    def _streak_days(self):
        """The day records the streak and the activity strip share, worked out once."""
        if self._review_days is None:
            self._review_days = streak_days(self.schedules, self.today) if self.reviews_on else []
        return self._review_days

    # --- Sibling suggestions (R-28) ---

    def _current(self, due_problem_id):
        """Suggestion rows for the review now due on this problem."""
        due = self.due_now.get(due_problem_id)
        if due is None:
            return []
        return [s for s in self._suggestions if s["due_problem_id"] == due_problem_id and s["date"] >= due]

    def hidden(self, problem_id):
        """Whether the site filter hides this problem from new problems and siblings (R-36)."""
        if not self.hidden_sites:
            return False
        cache = self.__dict__.setdefault("_hidden_cache", {})
        if problem_id not in cache:
            p = self.problem(problem_id)
            cache[problem_id] = not p["is_custom"] and is_hidden(p["link"], p["patterns"], self.advanced,
                                                                  self.hidden_sites)
        return cache[problem_id]

    def active_suggestion(self, due_problem_id):
        # A sibling from a site hidden since it was suggested is passed over, so a
        # new one is chosen; this does not count as a dismissal (R-36).
        for s in reversed(self._current(due_problem_id)):
            if (s["status"] == "active" and s["sibling_problem_id"] not in self.attempted
                    and not self.hidden(s["sibling_problem_id"])):
                return s
        return None

    def _problems_with(self, name):
        """Ids of problems with this pattern, indexed on first use."""
        if not hasattr(self, "_pattern_index"):
            self._pattern_index = {}
            for p in self.problems.values():
                for pattern in p["patterns"]:
                    self._pattern_index.setdefault(pattern, []).append(p["id"])
        return self._pattern_index.get(name, [])

    def reserved(self):
        result = set()
        for pid in self.due_now:
            s = self.active_suggestion(pid)
            if s:
                result.add(s["sibling_problem_id"])
        return result

    def sibling_for(self, due_problem_id):
        """The suggested sibling's id, choosing and saving one if needed, or None for the original."""
        existing = self.active_suggestion(due_problem_id)
        if existing:
            return existing["sibling_problem_id"]
        original = self.problems[due_problem_id]
        dismissed = {s["sibling_problem_id"] for s in self._current(due_problem_id) if s["status"] == "dismissed"}
        reserved = self.reserved()
        inactive = {name for name in self.advanced | self.quant | self.security if not self.active(name)}
        sharing = {pid for name in original["patterns"] for pid in self._problems_with(name)}

        def candidates(position_key):
            return [
                {
                    "id": p["id"], "position": p[position_key], "difficulty": p["difficulty"],
                    "patterns": p["patterns"], "attempted": p["id"] in self.tried(),
                    "reserved": p["id"] in reserved, "dismissed": p["id"] in dismissed,
                    "not_now": p["id"] in self.not_now,
                }
                for p in (self.problems[pid] for pid in sharing)
                if p[position_key] is not None and not p["is_custom"] and p["id"] != due_problem_id
                and not self.hidden(p["id"])
            ]

        # The reserve supplies a sibling only when no catalog problem qualifies (R-37).
        chosen = choose_sibling(original, candidates("catalog_position"), inactive, self.very_hard_on)
        if chosen is None:
            chosen = choose_sibling(original, candidates("reserve_position"), inactive, self.very_hard_on)
        if chosen is None:
            return None
        with self.conn:
            row_id = self.conn.execute(
                "INSERT INTO sibling_suggestions (due_problem_id, sibling_problem_id, status, date) VALUES (?, ?, 'active', ?)",
                (due_problem_id, chosen["id"], self.today),
            ).lastrowid
        self._suggestions.append({"id": row_id, "due_problem_id": due_problem_id,
                                  "sibling_problem_id": chosen["id"], "status": "active", "date": self.today})
        return chosen["id"]

    def review_of(self, problem_id, attempt_date):
        """The due problem whose review this attempt completes as a sibling, or None."""
        for pid, due in self.due_now.items():
            s = self.active_suggestion(pid)
            if s and s["sibling_problem_id"] == problem_id and attempt_date >= due:
                return pid
        return None

    # --- Recommendations (R-13 to R-16, R-27, R-29, R-32) ---

    def hint_eligible(self, problem_id):
        return hint_eligible(self.problem(problem_id)["patterns"], self.counts)

    def _unused_hints(self):
        """Ids of problems with a revealed, unused hint (R-27), read once for every problem shown."""
        if self._revealed is None:
            self._revealed = unused_hints(self.conn)
        return self._revealed

    def hint(self, problem_id):
        """Hint text if one is revealed and unused (R-27), otherwise None."""
        if problem_id not in self._unused_hints():
            return None
        return [{"name": n, "description": self.pattern_info[n]["description"]}
                for n in self.problem(problem_id)["patterns"]]

    def details_hidden(self, problem_id):
        """Whether this problem's patterns, difficulty, and review link stay hidden (R-61)."""
        if not self.hide_details:
            return False
        solved = is_solved([a["outcome"] for a in self.attempts if a["problem_id"] == problem_id])
        return details_hidden(True, solved, problem_id in self._unused_hints())

    def problem_context(self, problem_id, editing=False):
        """What the log page shows beside the form for one problem, without loading every problem.

        Patterns stay hidden, as on the problem page, while a beginner hint is on offer
        and neither the hint nor an attempt has revealed them (R-27). When `editing`, the
        review an attempt would complete and the hint rule are left out, since they apply
        only to a new attempt; so is the offer to reveal the hint or hidden details.
        """
        problem = self.problem(problem_id)
        if problem is None:
            return None
        attempts = [a for a in self.attempts if a["problem_id"] == problem_id]
        eligible = self.hint_eligible(problem_id)
        hint = self.hint(problem_id)
        completes = None if editing else self.review_of(problem_id, self.today)
        hidden = self.details_hidden(problem_id)
        return {
            "problem": problem,
            "patterns": [{"name": n, "score": self.scores.get(n, {}).get("score"), "attempts": self.counts.get(n, 0)}
                         for n in problem["patterns"]],
            "patterns_hidden": hidden or (eligible and not hint and not attempts),
            "details_hidden": hidden,
            "attempts": attempts[-3:][::-1],
            "attempt_count": len(attempts),
            "due": self.next_due(problem_id),
            "completes": self.problem(completes) if completes else None,
            "hint_used_up": bool(hint) and not editing,
            "hint_eligible": eligible and not editing,
            "hint": None if editing else hint,
            "offer_reveal": not editing and not hint and (eligible or hidden),
        }

    @staticmethod
    def order_position(problem):
        """Catalog order, then reserve problems most-solved first, then custom problems as added."""
        if problem["catalog_position"] is not None:
            return problem["catalog_position"]
        if problem["reserve_position"] is not None:
            return 10**8 + problem["reserve_position"]
        return 10**9 + problem["id"]

    def _interview_for(self, kind):
        """The interview in focus with only its patterns of this kind, so that each list
        follows the interview only for its own patterns (R-15, R-62, R-64)."""
        if not self.interview:
            return None
        return {**self.interview,
                "patterns": [n for n in self.interview["patterns"] if self.pattern_kind(n) == kind],
                "plan": [n for n in self.interview.get("plan") or () if self.pattern_kind(n) == kind]}

    def recommendations(self, kind=CODING):
        """The coding list, or with QUANT or SECURITY that kind's list (R-13, R-62, R-64). Each list
        takes only its own kind of problem, pattern, and due review, at its own current level."""
        def pool(position_key):
            return [
                {"id": p["id"], "position": p[position_key], "difficulty": p["difficulty"], "patterns": p["patterns"]}
                for p in self.problems.values()
                if p[position_key] is not None and not p["is_custom"] and not self.hidden(p["id"])
                and self.kind(p) == kind
            ]

        catalog, reserve = pool("catalog_position"), pool("reserve_position")
        due = [
            {"problem": pid, "patterns": self.problems[pid]["patterns"], "due": day,
             "position": self.order_position(self.problems[pid])}
            for pid, day in self.due_now.items() if self.kind(self.problems[pid]) == kind
        ]
        names = [p["name"] for p in self.patterns if self.pattern_kind(p["name"]) == kind]
        switchable, switched_on = self._switched[kind]
        counts = {n: self.counts[n] for n in names if n not in self.scores}
        scores = {n: s for n, s in self.scores.items() if n in names}
        interview = self._interview_for(kind)

        def build():
            return recommend({
                "patterns": names,
                "advanced": switchable,
                "catalog": catalog,
                "reserve": reserve,
                "scores": scores,
                "unscored_attempts": counts,
                "due": due,
                "excluded": self.tried() | self.not_now | self.reserved(),
                "targets": self.targets & set(names),
                "mastered": self.mastered & set(names),
                "level": self.level(kind),
                "advanced_on": switched_on,
                "very_hard_on": self.very_hard_on,
                "interview": interview,
            })

        # Siblings for the shown reviews are chosen first, so they are reserved
        # before new problems are picked (R-28). The reviews shown do not change.
        siblings = {}
        for item in build():
            if item["kind"] == REVIEW:
                siblings[item["problem"]] = self.sibling_for(item["problem"])
        items = build()
        result = []
        for item in items:
            original = None
            shown = item["problem"]
            if item["kind"] == REVIEW:
                original = item["problem"]
                shown = siblings.get(original) or original
            hint = self.hint_eligible(shown)
            hidden = self.details_hidden(shown)
            result.append({
                "problem": self.problems[shown],
                "original": self.problems[original] if original else None,
                "is_sibling": original is not None and shown != original,
                "kind": item["kind"],
                "hint_eligible": hint,
                "hint": self.hint(shown),
                "details_hidden": hidden,
                "due": self.due_now.get(original) if original else None,
                "reason": reason(
                    item, hint, self.scores, self.today,
                    original_title=self.problems[original]["title"] if original and shown != original else None,
                    interview=self.interview, hidden=hidden,
                ),
            })
        return result

    def review_queue(self):
        """Every review served now and those coming within c.QUEUE_DAYS days (R-42).

        A due review shows its sibling only when one is already suggested; choosing one
        here would set problems aside from recommendations for every due review (R-28).
        """
        if not self.reviews_on:
            return {"due": [], "upcoming": []}

        def row(pid, day, sibling=None, none_left=False):
            return {"problem": self.problem(pid), "due": day, "interval": self.schedules[pid][1][-1]["interval"],
                    "sibling": sibling, "none_left": none_left}

        due = sorted(self.due_now.items(), key=lambda x: (x[1], self.order_position(self.problem(x[0]))))
        rows = []
        for pid, day in due:
            s = self.active_suggestion(pid)
            # Every sibling was set aside, so the problem itself is the review (R-28).
            none_left = not s and any(x["status"] == "dismissed" for x in self._current(pid))
            rows.append(row(pid, day, self.problem(s["sibling_problem_id"]) if s else None, none_left))
        upcoming = [row(pid, day) for pid, day in upcoming_reviews(self.due, self.last_attempt, self.today,
                                                                     c.QUEUE_DAYS)]
        return {"due": rows, "upcoming": upcoming}

    def calendar_events(self):
        """Reviews for the calendar file (R-31), leaving out problems that will be old by
        their due date (R-12), which wait for newer reviews. Empty with reviews off (R-41)."""
        if not self.reviews_on:
            return []
        return [
            {"uid": f"review-{pid}-{day}@codecompass", "date": day,
             "summary": f"Review: {self.problems[pid]['title']}"}
            for pid, day in sorted(self.due.items(), key=lambda x: (x[1], x[0]))
            if pid in self.due_now or not is_stale(self.last_attempt[pid], max(day, self.today))
        ]

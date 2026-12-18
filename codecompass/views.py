import csv
import re
import io
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from markupsafe import Markup
from flask import (Blueprint, Response, abort, current_app, flash, g, has_request_context, jsonify, redirect,
                   render_template, request, url_for)

from . import backup, demo, erase, limits, picker, queries, remote
from . import sync as syncing
from .core.sync import (CRYPTOHACK_UNMATCHED, LEETCODE_NOTICE, PROFILE_URLS, batch_message, batch_outcome,
                        batch_skip, new_problem_details, outcome_choices, rating_changes, skip_message)
from .core.problem_refs import ID_HINTS, SITES, from_id, from_link, is_whole
from .core.exchange import COLUMNS, export_rows, plan_import, read_rows, references
from .core import companies as presets
from .core import filters, ordering, progress
from .core.dates import countdown, days_between, friendly_date, full_date, short_date
from .core.mastery import expected_level_index
from .core.plan import joined_patterns, merged_plan, prep_plan
from .core.timing import median_times
from .core.reasons import details_hidden
from .core.recommend import active_interview
from .core.reviews import ics, review_attempt_ids, schedules
from .core.resources import AUDIENCES
from .core.sites import FILTER_SITES, KINDS, site_label
from .state import PROBLEM_KINDS, QUANT, SECURITY, Snapshot
from .core import constants as c
from .core.validation import MESSAGES as VALIDATION_MESSAGES
from .core.validation import (
    OUTCOME_DEFINITIONS,
    OUTCOME_LABELS,
    format_clock,
    format_minutes,
    validate_accounts,
    validate_attempt,
    validate_interview,
    validate_link,
    validate_note,
    validate_problem,
    validate_settings,
)
from .core.validation import local_path, web_link
from .db import get_db, hosted

bp = Blueprint("main", __name__)

TOO_MANY_UPLOADS = "Too many files uploaded in the last few minutes. Wait a little and try again."


def utc_offset():
    """Hosted mode: the browser's offset from UTC, which base.html keeps in a cookie, since the
    server's own clock is in UTC. Local mode uses the computer's time zone instead."""
    try:
        minutes = int(request.cookies.get("tz", "0"))
    except ValueError:
        minutes = 0
    return timedelta(minutes=max(-14 * 60, min(14 * 60, minutes)))


def today():
    """The user's local date. Only routes read the clock."""
    if has_request_context() and hosted():
        return (datetime.now(timezone.utc) + utc_offset()).date().isoformat()
    return date.today().isoformat()


def now_seconds():
    return int(time.time())


def row_id(text):
    """A row's id from a form or the address. Anything else, such as a number too long to be
    one, raises ValueError, which Flask's `get(..., type=row_id)` reads as no id."""
    if not is_whole(text):
        raise ValueError("not a row id")
    return int(text)


@bp.before_request
def end_erase_undo():
    """Saving anything after deleting all data makes the deletion final, so Undo can never
    overwrite a fresh start (R-39). The copy also expires after c.UNDO_DAYS. A hosted sync step
    is not something the user saved: every open page sends one each second while a sync runs,
    and deleting all data or restoring stops that sync (transfer.clear_account)."""
    if request.endpoint in ("main.erase_data", "main.undo_erase", "main.restore_backup", "main.sync_step"):
        return
    conn, database = get_db(), current_app.config["DATABASE"]
    if not conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (erase.MARK,)).fetchone():
        return
    if request.method == "POST" or not erase.can_undo(conn, database, today()):
        erase.discard(conn, database)


def local_date(seconds):
    """The user's local date for a Unix time from a synced site. Local mode's background sync
    calls it outside any request."""
    if has_request_context() and hosted():
        return (datetime.fromtimestamp(seconds, timezone.utc) + utc_offset()).date().isoformat()
    return datetime.fromtimestamp(seconds).date().isoformat()


@bp.app_template_filter("web_link")
def web_link_filter(url):
    """A stored link, only if it is a web link; templates show anything else as text."""
    return web_link(url)


@bp.app_template_global()
def pattern_guides(name):
    """The curated guides for a pattern (R-59), in the order its page lists them."""
    return current_app.extensions.get("pattern_guides", {}).get(name, [])


@bp.app_template_filter("audience")
def audience_filter(audience):
    return AUDIENCES.get(audience, audience)


@bp.app_template_filter("clock")
def clock_filter(seconds):
    return format_clock(seconds)


@bp.app_template_filter("outcome")
def outcome_filter(outcome):
    return OUTCOME_LABELS.get(outcome, outcome)


def attempt_form(template, form, errors, picked=None, **extra):
    """The log or edit page: the form, and beside it the chosen problem and, for a new
    attempt, the recommendations to pick from."""
    conn = get_db()
    snap = Snapshot(conn, today())
    editing = extra.get("attempt") is not None
    chosen = str(form.get("problem_id", ""))
    context = snap.problem_context(int(chosen), editing=editing) if is_whole(chosen) else None
    practice = [] if editing else [
        {**r, "label": picker.label_for(conn, r["problem"]["id"])} for r in snap.recommendations()
    ]
    # The quant and security lists, each while it is in use (R-62, R-64).
    quant_practice, security_practice = (
        [] if editing or not snap.shows(kind) else [
            {**r, "label": picker.label_for(conn, r["problem"]["id"])} for r in snap.recommendations(kind)]
        for kind in (QUANT, SECURITY))
    return render_template(
        template,
        form=form,
        errors=errors,
        picked=picked,
        context=context,
        practice=practice,
        quant_practice=quant_practice,
        security_practice=security_practice,
        # The server's own messages, so checks made as fields are left say exactly what saving would.
        check_messages={
            "date_format": VALIDATION_MESSAGES["date_format"], "date_future": VALIDATION_MESSAGES["date_future"],
            "time": VALIDATION_MESSAGES["time"], "outcome": VALIDATION_MESSAGES["outcome"],
        },
        max_seconds=c.MAX_STORED_NUMBER,
        sites=SITES,
        id_hints=ID_HINTS,
        outcomes=c.OUTCOMES,
        outcome_labels=OUTCOME_LABELS,
        outcome_definitions=OUTCOME_DEFINITIONS,
        today=today(),
        **extra,
    ), (400 if errors else 200)


def checked_attempt(conn, form, hint_check=True):
    """Resolve the problem and validate the attempt. Returns (values, errors, picker error)."""
    problem_id, picked = picker.resolve(conn, form)
    hint = hint_check and problem_id is not None and queries.unused_hint(conn, problem_id)
    values, errors = validate_attempt(form, today(), problem_id, hint)
    if picked:
        errors["problem"] = picked["message"]
    return values, errors, picked


def without_hidden_levels(conn, results):
    """Picker results with the difficulty left out of each unsolved problem's, when the
    user hides details until solved (R-61)."""
    if queries.current_settings(conn)["hide_details"] != "1":
        return results
    solved, revealed = queries.solved_problems(conn), queries.unused_hints(conn)
    for result in results:
        if details_hidden(True, result["id"] in solved, result["id"] in revealed):
            result["difficulty"] = None
    return results


@bp.route("/problems/search")
def search_problems():
    """Title search for the problem picker (R-38). Reads only the local database."""
    conn = get_db()
    return jsonify(without_hidden_levels(conn, picker.search(conn, request.args.get("q", ""))))


@bp.route("/problems/check")
def check_problem():
    """What saving the log form would say about a typed title: the message, or null when it names
    one problem. The form asks as the field is left, so the answer is always the one saving gives."""
    _, error = picker.resolve(get_db(), {"problem": request.args.get("title", "")})
    return jsonify({"message": error["message"] if error else None})


@bp.route("/problems/find")
def find_problem():
    """Site and ID lookup for the problem picker (R-38). Reads only the local database."""
    conn = get_db()
    site = request.args.get("site", "")
    found = picker.find_by_ref(conn, site, request.args.get("ref", ""))
    show_custom = site == picker.OTHER or found["link"] is not None
    return jsonify({
        "problem": without_hidden_levels(conn, [picker.as_result(found["row"])])[0] if found["row"] else None,
        "message": found["message"],
        "custom_url": picker.custom_url_for(found) if show_custom and not found["row"] else None,
    })


@bp.route("/")
def dashboard():
    conn = get_db()
    snap = Snapshot(conn, today())
    return render_template(
        "dashboard.html",
        sync_pending=syncing.pending_count(conn),
        due_count=len(snap.due_now),
        streak=snap.streak(),
        recommendations=snap.recommendations(),
        # The quant and security lists and levels, each shown only while in use (R-62, R-64).
        quant_recommendations=snap.recommendations(QUANT) if snap.shows(QUANT) else None,
        quant_level=snap.level(QUANT) if snap.shows(QUANT) else None,
        security_recommendations=snap.recommendations(SECURITY) if snap.shows(SECURITY) else None,
        security_level=snap.level(SECURITY) if snap.shows(SECURITY) else None,
        patterns=snap.pattern_rows(),
        interview=snap.interview,
        level=snap.level(),
        activity=snap.activity(),
        reviews_on=snap.reviews_on,
        week=progress.week_progress(progress.day_totals(snap.attempts), snap.today,
                                    int(snap.settings["weekly_goal"])),
        new_user=not snap.attempts,  # R-57: the getting-started panel, in both modes.
    )


@bp.post("/demo")
def load_demo():
    """Hosted mode: fill an account that has no attempts with the demo history (R-25), so a
    tester sees scores, reviews, and recommendations at once. Deleting all data removes it."""
    conn = get_db()
    if not hosted():
        abort(404)
    if demo.has_own_data(conn):
        flash("The demo history can only be loaded into an account with no practice of its own yet. "
              "Delete all data in settings first if you want to try it.")
        return redirect(url_for("main.dashboard"))
    demo.build(conn, today())
    flash("Loaded 8 weeks of made-up practice. Delete all data in settings when you want to start for real.")
    return redirect(url_for("main.dashboard"))


@bp.route("/progress")
def progress_page():
    """Every pattern's score over time on one chart, and the biggest movers (R-48)."""
    snap = Snapshot(get_db(), today())
    days, series = snap.all_score_histories()
    rising, falling = snap.movers()
    latest = sorted(((name, snap.scores[name]["score"]) for name in series if name in snap.scores),
                    key=lambda x: -x[1])
    return render_template("progress.html", chart=progress_chart(days, series), latest=latest,
                           rising=rising, falling=falling, days=c.MOVERS_DAYS,
                           min_attempts=c.MIN_ATTEMPTS)


def progress_chart(days, series, width=760, height=300, left=40, right=16, top=14, bottom=30):
    """Positions for every pattern's score line on one chart, on the same weekly points."""
    if len(days) < 2 or not series:
        return None
    span = len(days) - 1

    def x(i):
        return round(left + (width - left - right) * i / span, 1)

    def y(score):
        return round(top + (height - top - bottom) * (1 - score / 100), 1)

    lines = []
    for name, scores in series.items():
        points = [{"x": x(i), "y": y(s), "date": days[i], "score": round(s)} for i, s in enumerate(scores)
                  if s is not None]
        lines.append({"name": name, "points": points,
                      "line": " ".join(f"{p['x']},{p['y']}" for p in points)})
    return {"width": width, "height": height, "left": left, "right": width - right, "lines": lines,
            "guides": [{"value": v, "y": y(v)} for v in (0, 40, 70, 100)], "first": days[0], "last": days[-1],
            "axis": height - bottom}


@bp.route("/patterns/<name>")
def pattern(name):
    """A pattern's score over time and the attempts behind it (R-09, R-10).

    The attempts list newest first; `sort` and `order` pick another column. The sort
    lives in this page's address, so each pattern keeps its own.
    """
    snap = Snapshot(get_db(), today())
    info = snap.pattern_info.get(name) or abort(404)
    key, order = ordering.chosen_sort(request.args.get("sort"), request.args.get("order"))
    columns = [{"key": k, "label": label, "next": ordering.next_order(k, key, order),
                "aria": ("ascending" if order == "asc" else "descending") if k == key else "none"}
               for k, label in (("date", "Date"), ("problem", "Problem"), ("difficulty", "Difficulty"),
                                ("outcome", "Outcome"))]
    return render_template(
        "pattern.html",
        pattern=info,
        score=snap.scores.get(name, {}).get("score"),
        expected=c.LEVELS[expected_level_index(snap.scores[name]["score"])] if name in snap.scores else None,
        times=median_times(snap.by_pattern[name]),
        rows=ordering.sort_rows(snap.by_pattern[name], key, order),
        columns=columns, sort=key, order=order,
        levels=c.LEVELS, outcomes=c.OUTCOMES,
        min_attempts=c.MIN_ATTEMPTS,
        chart=history_chart(snap.score_history(name)),
        guides=pattern_guides(name),
        links=queries.pattern_links_for(snap.conn, queries.pattern_id(snap.conn, name)),
    )


@bp.post("/patterns/<name>/links")
def add_pattern_link(name):
    """Keep the user's own guide for a pattern, beside the curated ones (R-59)."""
    conn = get_db()
    pattern_id = queries.pattern_id(conn, name) or abort(404)
    values, error = validate_link(request.form.get("url"), request.form.get("label"))
    if error:
        flash(error)
    else:
        queries.add_pattern_link(conn, pattern_id, values)
        flash("Link added.")
    return redirect(url_for("main.pattern", name=name) + "#guides")


@bp.post("/patterns/<name>/links/<int:link_id>/delete")
def delete_pattern_link(name, link_id):
    conn = get_db()
    pattern_id = queries.pattern_id(conn, name) or abort(404)
    queries.delete_pattern_link(conn, pattern_id, link_id) or abort(404)
    flash("Link removed.")
    return redirect(url_for("main.pattern", name=name) + "#guides")


def history_chart(points, width=640, height=180, pad=28):
    """Positions for the score history line on a pattern's page."""
    scored = [(i, p) for i, p in enumerate(points) if p["score"] is not None]
    if len(scored) < 2:
        return None
    span = max(len(points) - 1, 1)

    def x(i):
        return round(pad + (width - 2 * pad) * i / span, 1)

    def y(score):
        return round(height - pad - (height - 2 * pad) * score / 100, 1)

    dots, before = [], None
    for i, p in scored:
        shown = round(p["score"])
        dots.append({"x": x(i), "y": y(p["score"]), "date": p["date"], "score": p["score"], "shown": shown,
                     "old": before, "change": None if before is None else shown - before,
                     "attempts": p.get("attempts", 0), "since": p.get("since")})
        before = shown
    return {
        "width": width,
        "height": height,
        "line": " ".join(f"{d['x']},{d['y']}" for d in dots),
        "dots": dots,
        "guides": [{"value": v, "y": y(v)} for v in (0, 40, 70, 100)],
        "left": pad,
        "right": width - pad,
        "first": points[0]["date"],
        "last": points[-1]["date"],
    }


@bp.route("/problems/<int:problem_id>/context")
def problem_context(problem_id):
    """The "This problem" card on the log page, fetched when a problem is picked. Local only."""
    context = Snapshot(get_db(), today()).problem_context(problem_id, editing=bool(request.args.get("editing")))
    if context is None:
        abort(404)
    return render_template("_log_context.html", context=context)


@bp.post("/problems/<int:problem_id>/hint")
def reveal_hint(problem_id):
    conn = get_db()
    queries.get_problem(conn, problem_id) or abort(404)
    if not queries.unused_hint(conn, problem_id):
        with conn:
            conn.execute("INSERT INTO hint_reveals (problem_id, date) VALUES (?, ?)", (problem_id, today()))
    return redirect(local_path(request.form.get("next", "")) or url_for("main.dashboard"))


@bp.post("/problems/<int:problem_id>/not-now")
def not_now(problem_id):
    conn = get_db()
    queries.get_problem(conn, problem_id) or abort(404)
    review_of = request.form.get("review_of", type=row_id)
    suggestion_id = ""
    with conn:
        not_now_id = conn.execute(
            "INSERT INTO not_now (problem_id, date) VALUES (?, ?)", (problem_id, today())
        ).lastrowid
        if review_of:
            row = conn.execute(
                """SELECT id FROM sibling_suggestions
                   WHERE due_problem_id = ? AND sibling_problem_id = ? AND status = 'active'
                   ORDER BY id DESC LIMIT 1""",
                (review_of, problem_id),
            ).fetchone()
            if row:
                suggestion_id = row["id"]
                conn.execute(
                    "UPDATE sibling_suggestions SET status = 'dismissed', date = ? WHERE id = ?",
                    (today(), suggestion_id),
                )
    # The category carries what Undo needs to reverse this.
    flash("Hidden from recommendations for 7 days.", f"undo:{not_now_id}:{suggestion_id}")
    if request.form.get("next") == "reviews" and review_of:
        # From the review queue: choose the next sibling now, and stay on the queue (R-42). A review
        # logged in another tab since the queue opened is no longer due, so it gets none.
        snap = Snapshot(conn, today())
        if review_of in snap.due_now:
            snap.sibling_for(review_of)
        return redirect(url_for("main.review_queue") + f"#review-{review_of}")
    return redirect(url_for("main.dashboard"))


@bp.route("/reviews")
def review_queue():
    """Every review due now and the ones coming in the next weeks (R-42)."""
    snap = Snapshot(get_db(), today())
    return render_template("reviews.html", queue=snap.review_queue(), reviews_on=snap.reviews_on,
                           days=c.QUEUE_DAYS)


@bp.post("/not-now/undo")
def undo_not_now():
    """Reverse a "not now" (R-29): show the problem again, and restore a dismissed sibling."""
    conn = get_db()
    not_now_id = request.form.get("not_now_id", type=row_id)
    suggestion_id = request.form.get("suggestion_id", type=row_id)
    with conn:
        if not_now_id:
            conn.execute("DELETE FROM not_now WHERE id = ?", (not_now_id,))
        if suggestion_id:
            row = conn.execute(
                "SELECT due_problem_id FROM sibling_suggestions WHERE id = ? AND status = 'dismissed'",
                (suggestion_id,),
            ).fetchone()
            if row:
                # Drop any sibling chosen in its place, then bring the original back.
                conn.execute(
                    "DELETE FROM sibling_suggestions WHERE due_problem_id = ? AND id > ? AND status = 'active'",
                    (row["due_problem_id"], suggestion_id),
                )
                conn.execute("UPDATE sibling_suggestions SET status = 'active' WHERE id = ?", (suggestion_id,))
    flash("Recommendation restored.")
    return redirect(url_for("main.dashboard"))


@bp.route("/reviews.ics")
def reviews_calendar():
    snap = Snapshot(get_db(), today())
    body = ics(snap.calendar_events(), today())
    return Response(body, mimetype="text/calendar",
                    headers={"Content-Disposition": "attachment; filename=codecompass-reviews.ics"})


@bp.route("/log", methods=["GET", "POST"])
def log_attempt():
    conn = get_db()
    if request.method == "GET":
        form = {"date": today()}
        chosen = request.args.get("problem", type=row_id)
        if chosen and queries.get_problem(conn, chosen):
            form["problem"] = picker.label_for(conn, chosen)
            form["problem_id"] = str(chosen)
        return attempt_form("log.html", form, {})

    form = request.form.to_dict()
    values, errors, picked = checked_attempt(conn, form)
    if errors:
        return attempt_form("log.html", form, errors, picked)
    problem_id = values["problem_id"]
    values["review_of_problem_id"] = Snapshot(conn, today()).review_of(problem_id, values["date"])
    queries.add_attempt(conn, values)
    flash("Attempt saved.")
    return redirect(url_for("main.problem", problem_id=problem_id))


@bp.route("/attempts/<int:attempt_id>/edit", methods=["GET", "POST"])
def edit_attempt(attempt_id):
    conn = get_db()
    attempt = queries.get_attempt(conn, attempt_id) or abort(404)
    if request.method == "GET":
        form = {
            "problem": picker.label_for(conn, attempt["problem_id"]),
            "problem_id": str(attempt["problem_id"]),
            "date": attempt["date"],
            "outcome": attempt["outcome"],
            "time_minutes": format_minutes(attempt["time_seconds"]),
            "time_seconds": attempt["time_seconds"] or "",
            "notes": attempt["notes"] or "",
        }
        return attempt_form("log.html", form, {}, attempt=attempt)

    form = request.form.to_dict()
    values, errors, picked = checked_attempt(conn, form, hint_check=False)
    if errors:
        return attempt_form("log.html", form, errors, picked, attempt=attempt)
    problem_id = values["problem_id"]
    # A sibling attempt moved to another problem no longer completes that review.
    same = problem_id == attempt["problem_id"]
    values["review_of_problem_id"] = attempt["review_of_problem_id"] if same else None
    queries.update_attempt(conn, attempt_id, values)
    flash("Attempt updated.")
    return redirect(url_for("main.problem", problem_id=problem_id))


@bp.post("/attempts/<int:attempt_id>/delete")
def delete_attempt(attempt_id):
    conn = get_db()
    attempt = queries.get_attempt(conn, attempt_id) or abort(404)
    item_id = queries.delete_attempt(conn, attempt_id, today())
    # The category carries what Undo needs; base.html shows it as a toast.
    flash("Attempt deleted.", f"undo-delete:{item_id}")
    return redirect(url_for("main.problem", problem_id=attempt["problem_id"]))



@bp.route("/history")
def history():
    """A calendar of problems solved per day with the year's stats (R-40), and the attempts
    grouped by day, newest first, with reviews marked (R-12).

    `year` picks a calendar year for the calendar instead of the past 12 months; `until`
    starts the list at an earlier day, which is where a day in the calendar links. The
    list can be filtered (core/filters.py); the calendar always shows every attempt.
    """
    conn = get_db()
    now = today()
    # One read of the attempts, newest first, serves the calendar, the review marks, and the list.
    every = [dict(a) for a in queries.recent_attempts(conn, limit=None)]
    settings_now = queries.current_settings(conn)
    goal = int(settings_now["weekly_goal"])
    totals = progress.day_totals(every)
    years = progress.years(totals, now)
    year = request.args.get("year", type=int)
    if year not in years:
        year = None
    first, last, label = progress.period(year, now)
    until = request.args.get("until", "")
    until = until if progress.is_date(until) else None
    # With reviews off (R-41), no attempt is marked as a review and there is no Reviews only filter.
    reviews_on = settings_now["reviews_on"] == "1"
    reviews = review_attempt_ids(schedules(every)) if reviews_on else set()
    patterns = queries.patterns_by_problem(conn, {a["problem_id"] for a in every})
    rows = [{**a, "review": a["id"] in reviews, "site": site_label(a["link"]), "patterns": patterns.get(a["problem_id"], [])}
            for a in every if until is None or a["date"] <= until]
    sites = sorted({r["site"] for r in rows})
    present = {name for r in rows for name in r["patterns"]}
    pattern_names = [p["name"] for p in queries.patterns(conn) if p["name"] in present]
    chosen = filters.read_history(request.args, set(sites), set(pattern_names))
    if not reviews_on:
        chosen.pop("reviews", None)
    matched = [r for r in rows if filters.history_match(r, chosen)]
    attempts = matched[:c.HISTORY_LIMIT]
    days, week = [], None
    for a in attempts:
        if not days or days[-1]["date"] != a["date"]:
            day = date.fromisoformat(a["date"])
            starts_week = week is not None and day.isocalendar()[:2] != week
            week = day.isocalendar()[:2]
            days.append({"date": a["date"], "label": friendly_date(a["date"], now, within=1), "attempts": [],
                         "week_start": starts_week})
        days[-1]["attempts"].append(a)
    calendar = {
        "label": label, "year": year, "years": years, "first": first, "last": last,
        "weeks": progress.weeks(first, last, totals, now, goal), "stats": progress.stats(totals, first, last),
        "goal": goal,
        "shades": c.CALENDAR_SHADES,
    }
    options = {"outcome": [(o, OUTCOME_LABELS[o]) for o in c.OUTCOMES],
               "difficulty": [(level, level.capitalize()) for level in c.LEVELS],
               "site": [(s, s) for s in sites], "pattern": [(n, n) for n in pattern_names],
               "method": list(filters.METHODS.items())}
    return render_template("history.html", days=days, attempts=attempts, calendar=calendar, until=until,
                           listed={d["date"] for d in days}, outcome_labels=OUTCOME_LABELS,
                           filters=chosen, options=options, matched=len(matched), total=len(rows),
                           reviews_on=reviews_on)


@bp.app_context_processor
def running_sync():
    """In hosted mode, whether the account's sync is running, so every page carries it on (R-54)."""
    if not hosted() or g.get("user_id") is None or request.endpoint in (None, "static", "main.sync_page"):
        return {}
    job = syncing.stored_job(get_db())
    return {"sync_step_url": url_for("main.sync_step")} if job and not job.done else {}


@bp.app_context_processor
def form_limits():
    """Limits the forms show, from core/constants.py, so a changed constant changes the form too,
    and the sites this mode syncs (R-33), as the pages name them."""
    return {"sync_names": "Codeforces, AtCoder, or CryptoHack" if hosted() else "Codeforces, AtCoder, LeetCode, or CryptoHack",
            "limits": {"plan_daily_default": c.PLAN_DAILY_DEFAULT, "plan_daily_max": c.PLAN_DAILY_MAX,
                       "max_weekly_goal": c.MAX_WEEKLY_GOAL, "target_slots": c.MAX_TARGET_SLOTS}}


@bp.app_template_filter("day_label")
def day_label(text):
    """A date in full, such as "Tue 11 Nov 2026"."""
    return full_date(text)


def _time(text, label):
    """A date as shown on a page: `label` in a <time>, with the full date on hover."""
    if not text:
        return ""
    return Markup('<span class="when" title="{}"><time datetime="{}">{}</time></span>').format(
        full_date(text), text, label)


@bp.app_template_filter("when")
def when_filter(text, within=6):
    """"Today", "in 3 days", "5 days ago" near today, otherwise "Tue 10 Nov"."""
    return _time(text, friendly_date(text, today(), within)) if text else ""


@bp.app_template_filter("short_day")
def short_day_filter(text):
    """"Tue 10 Nov", with the year when it is not this year."""
    return _time(text, short_date(text, today())) if text else ""


@bp.app_template_filter("site")
def site_filter(link):
    """Where a problem is from: "LeetCode", "Codeforces", another site's address, or "Custom"."""
    return site_label(link)


@bp.app_template_filter("outcome_mark")
def outcome_mark_filter(outcome):
    """The outcome's mark, as on History: filled, half, ring, or cross. Decorative; the label follows."""
    return Markup('<span class="o-mark o-{}" aria-hidden="true"></span>').format(outcome)


@bp.route("/problems/<int:problem_id>")
def problem(problem_id):
    conn = get_db()
    row = queries.get_problem(conn, problem_id) or abort(404)
    snap = Snapshot(conn, today())
    return render_template(
        "problem.html",
        problem=row,
        patterns=queries.problem_patterns(conn, problem_id),
        attempts=queries.attempts_for_problem(conn, problem_id),
        review=snap.review_info(problem_id),
        note=queries.note_for(conn, problem_id),
        links=queries.links_for(conn, problem_id),
        reviews_on=snap.reviews_on,
        scores={name: s["score"] for name, s in snap.scores.items()},
        hint_eligible=snap.hint_eligible(problem_id),
        hint=snap.hint(problem_id),
        details_hidden=snap.details_hidden(problem_id),
    )


@bp.post("/problems/<int:problem_id>/notes")
def save_problem_note(problem_id):
    """Save the problem's note (R-45). The page's script saves as you type (X-Autosave)."""
    conn = get_db()
    queries.get_problem(conn, problem_id) or abort(404)
    note, error = validate_note(request.form.get("note"))
    autosave = request.headers.get("X-Autosave") == "1"
    if error:
        if autosave:
            return jsonify({"saved": False, "error": error}), 400
        flash(error)
    else:
        queries.save_note(conn, problem_id, note, today())
        if autosave:
            return jsonify({"saved": True})
        flash("Note saved.")
    return redirect(url_for("main.problem", problem_id=problem_id) + "#notes")


@bp.post("/problems/<int:problem_id>/links")
def add_problem_link(problem_id):
    """Keep a solution or editorial link for the problem (R-45)."""
    conn = get_db()
    queries.get_problem(conn, problem_id) or abort(404)
    values, error = validate_link(request.form.get("url"), request.form.get("label"))
    if error:
        flash(error)
    else:
        queries.add_link(conn, problem_id, values)
        flash("Link added.")
    return redirect(url_for("main.problem", problem_id=problem_id) + "#notes")


@bp.post("/problems/<int:problem_id>/links/<int:link_id>/delete")
def delete_problem_link(problem_id, link_id):
    queries.delete_link(get_db(), problem_id, link_id) or abort(404)
    flash("Link removed.")
    return redirect(url_for("main.problem", problem_id=problem_id) + "#notes")


@bp.route("/problems/new", methods=["GET", "POST"])
def new_problem():
    conn = get_db()
    patterns = queries.patterns(conn)
    if request.method == "GET":
        form = {"link": request.args.get("link", ""), "title": request.args.get("title", "")}
        if request.args.get("difficulty") in c.LEVELS:
            form["difficulty"] = request.args["difficulty"]
        chosen, lookup = [], {"site": request.args.get("site", ""), "ref": request.args.get("ref", "") or form["link"]}
        if request.args.get("lookup"):
            form, chosen, lookup = run_lookup(conn, form, lookup, [p["name"] for p in patterns])
        return render_template("problem_new.html", form=form, chosen=chosen, errors={}, patterns=patterns,
                               levels=c.LEVELS, lookup=lookup)

    form = request.form.to_dict()
    chosen = request.form.getlist("patterns")
    values, errors = validate_problem(form, chosen, {p["name"]: p["category"] for p in patterns})
    existing = values["link"] and queries.problem_by_link(conn, values["link"])
    if existing:
        flash("That problem already exists, so you can log it here.")
        return redirect(url_for("main.log_attempt", problem=existing["id"]))
    if errors:
        return render_template(
            "problem_new.html", form=form, chosen=chosen, errors=errors, patterns=patterns, levels=c.LEVELS,
            lookup={"site": "", "ref": form.get("link", "")},
        ), 400
    problem_id = queries.add_custom_problem(conn, values)
    flash("Problem added. Log your attempt below.")
    return redirect(url_for("main.log_attempt", problem=problem_id))


LOOKUP_SITES = {"codeforces": "Codeforces", "atcoder": "AtCoder"}
LOOKUP_MESSAGES = {
    "unrecognized": "Enter a Codeforces or AtCoder problem ID, such as 1520A or abc300_a, or paste its link.",
    "not_found": "{site} has no problem with that ID. Check it, or enter the details by hand.",
    "refused": "{site} refused the request, so the lookup stopped. Try again later, or enter the details by hand.",
    "failed": "Could not reach {site}. Check your connection, or enter the details by hand.",
    "busy": "{site} is busy with other requests from CodeCompass. Try again in a few seconds, or enter the details by hand.",
}


def run_lookup(conn, form, lookup, pattern_names):
    """Fill the custom-problem form from a Codeforces or AtCoder lookup (R-35). Saves nothing.

    Returns (form, chosen patterns, lookup state with a message and, for a problem
    already in CodeCompass, that problem).
    """
    site, ref = lookup["site"], lookup["ref"].strip()
    link = from_id(site, ref) if site in LOOKUP_SITES else None
    found = from_link(link) if link else None
    if not found or found[0] not in LOOKUP_SITES:
        return form, [], {**lookup, "message": LOOKUP_MESSAGES["unrecognized"]}
    site, link = found
    existing = queries.problem_by_link(conn, link)
    if existing:
        # No request is needed: the problem is already here, so it is shown instead of a duplicate.
        return {**form, "link": link}, [], {**lookup, "site": site, "existing": dict(existing)}
    # Hosted mode: every account shares the server's address, so lookups take turns with the
    # other accounts' requests to the site, as sync steps do (R-54).
    token = (remote.pacer.set(syncing.shared_pacer(conn, remote.wall_clock() + c.LOOKUP_WAIT_SECONDS))
             if hosted() else None)
    try:
        details = remote.lookup(site, link, pattern_names)
    except syncing.Later:
        message = LOOKUP_MESSAGES["busy"].format(site=SITES[site])
        return {**form, "link": link}, [], {**lookup, "site": site, "message": message}
    except remote.RequestFailed as error:
        message = LOOKUP_MESSAGES[error.kind].format(site=error.site)
        return {**form, "link": link}, [], {**lookup, "site": site, "message": message}
    finally:
        if token is not None:
            remote.pacer.reset(token)
    filled = {"title": details["title"], "link": details["link"], "difficulty": details["difficulty"],
              "rating": "" if details["rating"] is None else str(details["rating"])}
    missing = [name for name, value in (("level", details["difficulty"]), ("patterns", details["patterns"])) if not value]
    note = f"Filled in from {details['site']}. Check the details"
    note += f", choose the {' and '.join(missing)}," if missing else ","
    return filled, details["patterns"], {**lookup, "site": site, "message": note + " then add the problem.", "ok": True}


@bp.route("/settings", methods=["GET", "POST"])
def settings():
    """Starting difficulty, advanced, quant, security, and very hard switches, pattern targets
    and mastered patterns, the site filter, and review problems (R-13, R-32, R-36, R-41, R-62, R-64).

    The page's script saves each change as it is made (X-Autosave), and gets JSON
    back; without the script, Save settings posts the form as before.
    """
    conn = get_db()
    patterns = queries.patterns(conn)
    if request.method == "POST":
        values, errors = validate_settings(request.form, [p["name"] for p in patterns], FILTER_SITES, KINDS)
        if request.headers.get("X-Autosave") == "1":
            if errors:
                return jsonify({"saved": False, "errors": errors}), 400
            queries.save_settings(conn, values)
            return jsonify({"saved": True})
        if not errors:
            queries.save_settings(conn, values)
            flash("Settings saved.")
            return redirect(url_for("main.settings"))
        current = values
        status = 400
    else:
        current = queries.current_settings(conn)
        errors, status = {}, 200
    return settings_page(conn, current, errors, patterns, status)


def settings_page(conn, current, errors, patterns, status=200, usernames=None, account_errors=None):
    if usernames is None:
        usernames = {site: a["username"] for site, a in syncing.accounts(conn).items()}
    return render_template(
        "settings.html", current=current, errors=errors, patterns=patterns, levels=c.LEVELS,
        sites=[(site, SITES[site]) for site in FILTER_SITES], kinds=KINDS,
        sync_sites=[(site, SITES[site]) for site in syncing.sites_for(conn)], usernames=usernames,
        account_errors=account_errors or {}, leetcode_notice=LEETCODE_NOTICE,
    ), status


@bp.post("/settings/accounts")
def link_accounts():
    """Link a public username per site for sync (R-33). Only usernames are asked for (R-03)."""
    conn = get_db()
    values, errors = validate_accounts(request.form, syncing.sites_for(conn))
    if errors:
        current = queries.current_settings(conn)
        typed = {site: request.form.get(f"username:{site}", "") for site in syncing.sites_for(conn)}
        return settings_page(conn, current, {}, queries.patterns(conn), 400, typed, errors)
    syncing.link_accounts(conn, values)
    flash("Linked accounts saved." if any(values.values()) else "Linked accounts saved. No site is linked.")
    return redirect(url_for("main.settings") + "#accounts")


@bp.route("/help")
def help_page():
    """The help guide (R-58): shortcuts, every setting, and the basics. Numbers come from the
    rules' own values, so the guide changes when a rule's value does."""
    return render_template(
        "help.html",
        outcomes=[(o, OUTCOME_LABELS[o], OUTCOME_DEFINITIONS[o], c.FIRST_INTERVAL_DAYS[o]) for o in c.OUTCOMES],
        min_attempts=c.MIN_ATTEMPTS, fade_days=c.FADE_HALF_LIFE_DAYS, stale_days=c.STALE_REVIEW_DAYS,
        not_now_days=c.NOT_NOW_DAYS, leetcode_notice=LEETCODE_NOTICE, session_days=c.SESSION_DAYS,
        patterns=queries.patterns(get_db()), presets=company_presets(get_db()),
        preset_max=c.COMPANY_PRESET_MAX, preset_min_share=c.COMPANY_PRESET_MIN_SHARE,
        preset_min_problems=c.COMPANY_MIN_PROBLEMS,
    )


@bp.route("/settings/erase", methods=["GET", "POST"])
def erase_data():
    """Delete all the user's data after they confirm it, with an Undo (R-39).

    The settings page asks in a dialog; this page asks the same without JavaScript.
    """
    if request.method == "POST" and request.form.get("confirm") == "erase":
        erase.erase_all(get_db(), current_app.config["DATABASE"], today())
        flash("All your data was deleted.", "undo-erase")
        return redirect(url_for("main.settings"))
    return render_template("erase.html")


@bp.route("/settings/backup")
def download_backup():
    """Everything the user has, as one SQLite file (R-46)."""
    data = backup.snapshot(get_db())
    return Response(data, mimetype="application/vnd.sqlite3", headers={
        "Content-Disposition": f'attachment; filename="codecompass-backup-{today()}.sqlite"'})


@bp.route("/settings/restore", methods=["GET", "POST"])
def restore_backup():
    """Replace all data with a backup, after the user confirms, with Undo (R-46).

    The settings page asks in a dialog; this page asks the same without JavaScript.
    """
    if request.method == "POST":
        request.max_content_length = backup.MAX_BACKUP_BYTES
        upload = request.files.get("file")
        if not limits.allow(get_db(), f"upload:{g.get('user_id')}", c.UPLOAD_LIMIT, c.LIMIT_WINDOW_SECONDS):
            flash(TOO_MANY_UPLOADS)
            return render_template("restore.html"), 429
        if request.form.get("confirm") != "restore" or upload is None or not upload.filename:
            flash("Choose a backup file and confirm, or nothing is replaced.")
            return render_template("restore.html"), 400
        copy, error = backup.check(upload.read())
        if error:
            flash(error)
            return render_template("restore.html"), 400
        config = current_app.config
        backup.restore(get_db(), config["DATABASE"], copy, today(),
                       (config["PATTERNS_PATH"], config["CATALOG_PATH"], config.get("RESERVE_PATH")))
        flash("Your data was replaced with the backup.", "undo-erase")
        return redirect(url_for("main.settings"))
    return render_template("restore.html")


@bp.post("/settings/erase/undo")
def undo_erase():
    if erase.undo_erase(get_db(), current_app.config["DATABASE"], today()):
        flash("All your data was restored.")
    else:
        flash("That can no longer be undone.")
    return redirect(url_for("main.settings"))


def company_presets(conn):
    """The company presets (R-60) as the interview form uses them: {"names": {name or alias,
    casefolded: index}, "presets": [view, ...], "general": general_view, "own": how many
    companies have a preset of their own, "others": how many fill in the most common patterns}.
    Views are by name ignoring case: a preset_view, or for a company with no shares of its own,
    a fallback_view, listed only when there are common patterns to fill in. Shared and
    read-only, so the same for every user: built on first use and kept for the app's life,
    like the presets themselves. Callers must not change it."""
    cached = current_app.extensions.get("company_preset_views")
    if cached is None:
        cached = current_app.extensions["company_preset_views"] = _build_company_presets(conn)
    return cached


def _build_company_presets(conn):
    companies = current_app.extensions.get("company_presets", {})
    rows = queries.patterns(conn)
    categories = {p["name"]: p["category"] for p in rows}
    order = [p["name"] for p in rows]
    most_common = presets.general_view(presets.general(companies, order), categories, order)
    views, index = [], {}
    for key, company in sorted(companies.items(), key=lambda item: item[1]["company"].casefold()):
        if company["shares"]:
            view = presets.preset_view(company, categories, order)
        else:
            view = presets.fallback_view(company) if most_common else None
        if view:
            index[key] = len(views)
            views.append(view)
    names = {name: index[key] for name, key in presets.lookup_names(companies).items() if key in index}
    others = sum(1 for view in views if view.get("general"))
    return {"names": names, "presets": views, "general": most_common, "own": len(views) - others,
            "others": others}


def company_preset(data, name):
    """The view in `data` (company_presets) for a company name or alias, or None."""
    position = data["names"].get((name or "").strip().casefold())
    return None if position is None else data["presets"][position]


def interview_page(conn, form, chosen, errors, editing=None, status=200, notice=None, filling=False):
    """The interviews page: the list, with the one in focus marked, and the add or edit form (R-15).
    `notice` and `filling` report a company preset filled in without JavaScript (R-60)."""
    rows = queries.interviews(conn)
    focus = active_interview(
        [{"company": r["company"], "date": r["date"], "patterns": r["patterns"], "difficulty": r["target_difficulty"]}
         for r in rows],
        today(),
    )
    # Upcoming interviews first, nearest first; past ones after, most recent first.
    now = today()
    upcoming = [dict(r) for r in rows if r["date"] >= now]
    past = sorted((dict(r) for r in rows if r["date"] < now), key=lambda r: r["date"], reverse=True)
    for r in upcoming + past:
        r["countdown"] = countdown(now, r["date"], c.FOCUS_WINDOW_DAYS)
    data = company_presets(conn)
    return render_template(
        "interviews.html", interviews=upcoming + past, focus_date=focus["date"] if focus else None, today=now,
        window=c.FOCUS_WINDOW_DAYS, form=form, chosen=chosen, errors=errors, editing=editing,
        patterns=queries.patterns(conn), levels=c.LEVELS, weakest=c.PLAN_WEAKEST,
        presets=data, preset=company_preset(data, form.get("company")), preset_notice=notice, filling=filling,
    ), status


def filled_interview(conn, editing=None):
    """The form sent back with a company preset's patterns checked and nothing saved (R-60), for
    the fill button without JavaScript. A company with no preset keeps the patterns it had."""
    form = request.form.to_dict()
    data = company_presets(conn)
    found = company_preset(data, form.get("company"))
    saved = f"Nothing is saved until you {'save the changes' if editing else 'add the interview'}."
    if found and found.get("general"):
        chosen = [name for name, _ in data["general"]["patterns"]]
        notice = f"Filled in the most common patterns across companies. {saved}"
    elif found:
        chosen = [name for name, _ in found["patterns"]]
        notice = f"Filled in {len(chosen)} {'pattern' if len(chosen) == 1 else 'patterns'} for {found['company']}. {saved}"
    else:
        chosen = request.form.getlist("patterns")
        company = (form.get("company") or "").strip()
        notice = (f"There is no preset for {company}. Choose its patterns below." if company
                  else "Enter a company name first, then fill in its patterns.")
    return interview_page(conn, form, chosen, {}, editing=editing, notice=notice, filling=True)


def checked_interview(conn):
    names = [p["name"] for p in queries.patterns(conn)]
    return validate_interview(request.form, request.form.getlist("patterns"), names)


@bp.route("/interviews", methods=["GET", "POST"])
def interviews():
    conn = get_db()
    if request.method == "GET":
        return interview_page(conn, {}, [], {})
    if "fill_preset" in request.form:
        return filled_interview(conn)
    values, errors = checked_interview(conn)
    if errors:
        return interview_page(conn, request.form.to_dict(), request.form.getlist("patterns"), errors, status=400)
    queries.save_interview(conn, values)
    flash(f"Interview with {values['company']} added.")
    return redirect(url_for("main.interviews"))


@bp.route("/interviews/<int:interview_id>/plan")
def interview_plan(interview_id):
    """A day-by-day plan of patterns until an interview, with each day's problems solved (R-44)."""
    conn = get_db()
    interview = queries.get_interview(conn, interview_id) or abort(404)
    snap = Snapshot(conn, today())
    scores = {name: s["score"] for name, s in snap.scores.items()}
    # Shared with interviews on the same date; coding, quant, and security patterns each have
    # their own rotation, so each day can name all of them (R-62, R-64).
    plans = [snap.plan_patterns(interview["date"], kind) for kind in PROBLEM_KINDS]
    patterns = [name for plan in plans for name in plan]
    days = merged_plan(*(prep_plan(snap.today, interview["date"], plan) for plan in plans))
    solved = progress.day_totals(snap.attempts)
    target = interview["daily_target"] or c.PLAN_DAILY_DEFAULT
    for day in days:
        day["solved"] = solved.get(day["date"], {}).get("solved", 0)
        day["today"] = day["date"] == snap.today
    shared = [i["company"] for i in snap.interviews if i["date"] == interview["date"] and i["id"] != interview_id]
    return render_template("interview_plan.html", interview=interview, days=days, patterns=patterns, shared=shared,
                           scores=scores, target=target, own=bool(joined_patterns(snap.interviews, interview["date"])),
                           days_left=days_between(snap.today, interview["date"]),
                           weakest=c.PLAN_WEAKEST, window=c.FOCUS_WINDOW_DAYS)


@bp.route("/interviews/<int:interview_id>/edit", methods=["GET", "POST"])
def edit_interview(interview_id):
    conn = get_db()
    interview = queries.get_interview(conn, interview_id) or abort(404)
    if request.method == "GET":
        form = {"company": interview["company"], "date": interview["date"],
                "daily_target": str(interview["daily_target"] or c.PLAN_DAILY_DEFAULT),
                "target_difficulty": interview["target_difficulty"] or ""}
        return interview_page(conn, form, interview["patterns"], {}, editing=interview)
    if "fill_preset" in request.form:
        return filled_interview(conn, editing=interview)
    values, errors = checked_interview(conn)
    if errors:
        return interview_page(conn, request.form.to_dict(), request.form.getlist("patterns"), errors,
                              editing=interview, status=400)
    queries.save_interview(conn, values, interview_id)
    flash(f"Interview with {values['company']} updated.")
    return redirect(url_for("main.interviews"))


@bp.post("/interviews/<int:interview_id>/delete")
def delete_interview(interview_id):
    conn = get_db()
    interview = queries.get_interview(conn, interview_id) or abort(404)
    item_id = queries.delete_interview(conn, interview_id, today())
    flash(f"Interview with {interview['company']} deleted.", f"undo-delete:{item_id}")
    return redirect(url_for("main.interviews"))


@bp.post("/undo/<int:item_id>")
def undo_delete(item_id):
    """Restore a deleted attempt or interview (R-07, R-15)."""
    restored = queries.restore_deleted(get_db(), item_id, today())
    if restored is None:
        flash("That can no longer be undone.")
        return redirect(url_for("main.dashboard"))
    kind, row = restored
    if kind == "missing_problem":
        flash("That attempt can't be restored, because its problem is no longer in CodeCompass.")
        return redirect(url_for("main.history"))
    if kind == "attempt":
        flash("Attempt restored.")
        return redirect(url_for("main.problem", problem_id=row["problem_id"]))
    flash(f"Interview with {row['company']} restored.")
    return redirect(url_for("main.interviews"))


@bp.route("/attempts.csv")
def export_csv():
    """All attempts as CSV, in logged order (R-19)."""
    conn = get_db()
    attempts = queries.all_attempts(conn)
    problems = queries.problems_by_id(
        conn, {a["problem_id"] for a in attempts} | {a["review_of_problem_id"] for a in attempts if a["review_of_problem_id"]}
    )
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(export_rows(attempts, problems))
    # A byte-order mark lets spreadsheet apps read the file as UTF-8.
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="codecompass-attempts-{today()}.csv"'})


@bp.route("/import", methods=["GET", "POST"])
def import_csv():
    """Import attempts from a CSV file and report skipped rows (R-19, R-20)."""
    if request.method == "GET":
        return render_template("import.html", result=None, columns=COLUMNS)
    upload = request.files.get("file")
    error = None
    if not limits.allow(get_db(), f"upload:{g.get('user_id')}", c.UPLOAD_LIMIT, c.LIMIT_WINDOW_SECONDS):
        error = TOO_MANY_UPLOADS
    elif upload is None or not upload.filename:
        error = "Choose a CSV file to import."
    else:
        try:
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            error = "The file is not UTF-8 text. Save it from your spreadsheet as CSV UTF-8."
    if error:
        return render_template("import.html", result={"error": error}, columns=COLUMNS), 400
    conn = get_db()
    rows, header = read_rows(text)
    plan = plan_import(rows, header, queries.problems_matching(conn, *references(rows)),
                       queries.all_attempts(conn), {p["name"]: p["category"] for p in queries.patterns(conn)}, today(),
                       hinted=queries.unused_hints(conn))
    if plan["error"]:
        return render_template("import.html", result={"error": plan["error"]}, columns=COLUMNS), 400
    queries.apply_import(conn, plan)
    result = {"error": None, "rows": len(rows), "imported": len(plan["attempts"]),
              "created": [p["title"] for p in plan["new_problems"]], "skipped": plan["skipped"]}
    return render_template("import.html", result=result, columns=COLUMNS)


SYNC_MESSAGES = {
    "no_user": "{label}: no user named {username} was found. Check the username in settings.",
    "refused": "{source} refused the request, so the {label} sync stopped. Try again later.",
    "failed": "Could not reach {source}, so the {label} sync stopped. Check your connection and try again.",
    "stopped": "{label}: the sync stopped because of an unexpected problem, and nothing from it was saved. Try again.",
}


@bp.route("/sync")
def sync_page():
    """Synced submissions waiting for an outcome (R-33). Rating history is on the profile page.

    While a sync runs in the background the page shows its progress; once it ends,
    the next visit shows its results.
    """
    conn = get_db()
    job = sync_job(conn)
    if job:
        flash_sync_results(job.take_results() or [])
    accounts = syncing.accounts(conn)
    waiting = syncing.pending_items(conn)
    pattern_names = [p["name"] for p in queries.patterns(conn)]
    # Hints and patterns for every known problem at once, not a query per item.
    hinted = queries.unused_hints(conn)
    known_patterns = queries.patterns_by_problem(conn, {i["problem_id"] for i in waiting if i["problem_id"]})
    for item in waiting:
        item["choices"] = outcome_choices(item["accepted"])
        item["hint"] = item["problem_id"] in hinted
        if item["problem_id"]:
            item["match"] = {"difficulty": item["difficulty"], "patterns": known_patterns.get(item["problem_id"], []),
                             "new": False, "needs": False}
        else:
            item["details"] = new_problem_details(item["site"], item, pattern_names)
            d = item["details"]
            item["match"] = {"difficulty": d["difficulty"], "patterns": d["patterns"], "new": True,
                             "needs": not d["difficulty"] or not d["patterns"]}
        item["match"].update({"accepted": bool(item["accepted"]), "site": SITES[item["site"]], "date": item["date"]})
    present_sites = sorted({i["match"]["site"] for i in waiting})
    present = {name for i in waiting for name in i["match"]["patterns"]}
    shown_patterns = [n for n in pattern_names if n in present]
    chosen = filters.read_sync(request.args, set(present_sites), set(shown_patterns))
    items = [i for i in waiting if filters.sync_match(i["match"], chosen)]
    options = {"verdict": [("ac", "Accepted"), ("wa", "No accepted submission")],
               "difficulty": [(level, level.capitalize()) for level in c.LEVELS],
               "site": [(s, s) for s in present_sites], "pattern": [(n, n) for n in shown_patterns],
               "new": [("new", "New to CodeCompass"), ("known", "Already in CodeCompass")],
               "needs": [("yes", "Needs a level or patterns"), ("no", "Ready to save")]}
    return render_template(
        "sync.html",
        accounts=[(site, SITES[site], accounts[site]) for site in syncing.SYNC_SITES if site in accounts],
        last_synced={site: synced_label(a["last_synced"]) for site, a in accounts.items()},
        items=items, outcome_labels=OUTCOME_LABELS, outcome_definitions=OUTCOME_DEFINITIONS,
        leetcode_notice=LEETCODE_NOTICE, sites=SITES,
        progress=job.progress() if job and not job.done else None,
        step_url=url_for("main.sync_step") if hosted() else None,
        filters=chosen, options=options, waiting=len(waiting), back=request.query_string.decode(),
    )


SAFE_QUERY = re.compile(r"^[\w%=&.+\-]*$")


def sync_filters():
    """The sync page's query string, which its forms and links carry as "next", so saving,
    dismissing, or opening an item's details keeps the same view. Only a plain one is accepted."""
    query = request.values.get("next", "")
    return query if SAFE_QUERY.match(query) else ""


def sync_page_url():
    query = sync_filters()
    return url_for("main.sync_page") + (f"?{query}" if query else "")


def back_to_sync():
    return redirect(sync_page_url())


@bp.route("/profile")
def profile():
    """Contest rating over time and contest history for each linked account (R-34).

    Shows only what the last sync stored, so it works offline. Ratings never affect
    scores, review dates, or recommendations.
    """
    conn = get_db()
    accounts = syncing.accounts(conn)
    ratings = syncing.rating_history(conn)
    histories = []
    for site in syncing.SYNC_SITES:
        if site not in accounts:
            continue
        rows = rating_changes(site, ratings.get(site, []))
        username = accounts[site]["username"]
        histories.append({
            "site": site, "label": SITES[site], "username": username,
            "url": PROFILE_URLS[site].format(quote(username, safe="")),
            "synced": synced_label(accounts[site]["last_synced"]), "rows": rows, "chart": rating_chart(rows),
            "current": rows[-1]["rating"] if rows else None,
            "best": max(r["rating"] for r in rows) if rows else None,
        })
    return render_template("profile.html", histories=histories, leetcode_notice=LEETCODE_NOTICE)


def synced_label(stamp):
    """A stored UTC sync time in the user's local time, or None before the first sync."""
    if not stamp:
        return None
    if hosted():
        return (datetime.fromisoformat(stamp) + utc_offset()).strftime("%Y-%m-%d %H:%M")
    return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")


@bp.post("/sync")
def run_sync():
    """Run a sync the user started. A refused site stops its own sync and says so (R-03).

    The sync page's script asks for it to run in the background (X-Sync-Background),
    then shows its progress from /sync/progress. Without the script, the sync runs
    within this request, registered like a background one so that deleting, restoring,
    or Undo stops it, and the page shows the results when it ends.
    """
    conn = get_db()
    database = current_app.config["DATABASE"]
    if not syncing.accounts(conn):
        flash("Link a username in settings first.")
        return redirect(url_for("main.settings") + "#accounts")
    if hosted():
        # Hosted mode runs the sync in steps as pages ask (R-54); this request runs the first.
        running = syncing.stored_job(conn)
        running = running is not None and not running.done
        if not running and not limits.allow(conn, f"sync:{g.get('user_id')}", c.SYNC_START_LIMIT,
                                            c.LIMIT_WINDOW_SECONDS):
            message = "Too many syncs started in the last few minutes. Wait a little and try again."
            if request.headers.get("X-Sync-Background") == "1":
                return jsonify({"error": "limit", "message": message}), 429
            flash(message)
            return redirect(url_for("main.sync_page"))
        syncing.start_steps(conn, now_seconds())
        job = syncing.advance(conn, local_date, c.SYNC_STEP_SECONDS)
        if request.headers.get("X-Sync-Background") == "1":
            return jsonify(job.progress()), 202
        if running:
            flash("A sync is already running.")
        return redirect(url_for("main.sync_page"))
    if request.headers.get("X-Sync-Background") == "1":
        job = syncing.start(database, now_seconds(), local_date)
        return jsonify(job.progress()), 202
    job = syncing.start(database, now_seconds(), local_date, wait=True)
    if not job.done:
        flash("A sync is already running.")
    else:
        flash_sync_results(job.take_results() or [])
    return redirect(url_for("main.sync_page"))


def sync_job(conn):
    """The current sync, if any: the background one in local mode, the saved one in hosted mode."""
    if hosted():
        return syncing.stored_job(conn)
    return syncing.current_job(current_app.config["DATABASE"])


NO_SYNC = {"running": False, "done": True, "sites": []}


@bp.route("/sync/progress")
def sync_progress():
    """What a sync has read so far, for the progress on the sync page."""
    job = sync_job(get_db())
    return jsonify(job.progress() if job else NO_SYNC)


@bp.post("/sync/step")
def sync_step():
    """Hosted mode: run the account's sync a step further (R-54). Every open page asks, so the
    sync goes on while the user moves around the app. A form post (no JavaScript) returns to
    the sync page."""
    if not hosted():
        abort(404)
    job = syncing.advance(get_db(), local_date, c.SYNC_STEP_SECONDS)
    if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
        return jsonify(job.progress() if job else NO_SYNC)
    return redirect(url_for("main.sync_page"))


def flash_sync_results(results):
    for result in results:
        if result["error"]:
            flash(SYNC_MESSAGES[result["error"]].format(
                label=result["label"], source=result.get("source", result["label"]),
                username=result.get("username", "")))
        elif result["added"]:
            plural = "submission" if result["added"] == 1 else "submissions"
            flash(f"{result['label']}: {result['added']} new {plural} to confirm.")
        else:
            flash(f"{result['label']}: no new submissions.")


def pending_item(conn, item_id):
    item = syncing.get_item(conn, item_id) or abort(404)
    if item["status"] != "pending":
        abort(404)
    return item


@bp.post("/sync/items/<int:item_id>/dismiss")
def dismiss_sync_item(item_id):
    """Dismiss an item without an attempt; it does not come back (R-33)."""
    conn = get_db()
    pending_item(conn, item_id)
    syncing.set_status(conn, item_id, "dismissed")
    flash("Item dismissed.")
    return back_to_sync()


@bp.route("/sync/items/<int:item_id>", methods=["GET", "POST"])
def sync_item(item_id):
    """Confirm a synced item with an outcome, which makes it an attempt (R-33).

    An item whose problem is not in CodeCompass becomes a custom problem (R-02),
    with the site's rating and Codeforces tags mapped and the user supplying
    whatever is missing. Nothing is saved until an outcome is chosen.
    """
    conn = get_db()
    item = pending_item(conn, item_id)
    patterns = queries.patterns(conn)
    names = [p["name"] for p in patterns]
    details = None if item["problem_id"] else new_problem_details(item["site"], item, names)
    hint = bool(item["problem_id"]) and queries.unused_hint(conn, item["problem_id"])
    if request.method == "GET":
        return sync_item_page(item, details, patterns, hint, details["patterns"] if details else [],
                              {"difficulty": details["difficulty"]} if details else {}, {})

    form = request.form.to_dict()
    # The details form sends its own fields; a confirm from the list uses the mapped values.
    own = bool(details and form.get("details"))
    chosen = request.form.getlist("patterns") if own else (details["patterns"] if details else [])
    if details:
        form["difficulty"] = form.get("difficulty", "") if own else details["difficulty"]
    done, errors = confirm_sync_item(conn, item, form.get("outcome", ""), details, form.get("difficulty"),
                                     chosen, {p["name"]: p["category"] for p in patterns}, hint)
    if errors:
        return sync_item_page(item, details, patterns, hint, chosen, form, errors, 400)
    flash(f"Saved {item['title']} on {item['date']} as {OUTCOME_LABELS[form['outcome']].lower()}.")
    return back_to_sync()


def confirm_sync_item(conn, item, outcome, details, difficulty, chosen, names, hint, reviews=None):
    """Save a synced item as an attempt with `outcome`, adding its problem first if it is new (R-33).

    Returns (what was added, errors); nothing is saved when there are errors. `reviews`
    answers which due review the attempt completes as a sibling (a Snapshot, made here
    when not given).
    """
    errors = {}
    if outcome not in outcome_choices(item["accepted"]):
        errors["outcome"] = "Choose an outcome."
    problem_values = None
    if details:
        rating = "" if item["rating"] is None else str(item["rating"])
        # A CryptoHack solve that matched no problem has only a stand-in link, so its custom
        # problem has none (docs/rules.md).
        link = "" if item["problem_link"].startswith(CRYPTOHACK_UNMATCHED) else item["problem_link"]
        problem_values, problem_errors = validate_problem(
            {"title": item["title"], "link": link, "difficulty": difficulty or "", "rating": rating},
            chosen, names)
        errors.update(problem_errors)
    values, attempt_errors = validate_attempt({"date": item["date"], "outcome": outcome},
                                              today(), item["problem_id"] or 0, hint)
    for field, message in attempt_errors.items():
        errors.setdefault(field, message)
    if errors:
        return None, errors

    added = item["problem_id"] is None
    problem_id = item["problem_id"] or queries.add_custom_problem(conn, problem_values)
    hints = [r["id"] for r in conn.execute("SELECT id FROM hint_reveals WHERE problem_id = ? AND used = 0",
                                           (problem_id,))]
    values["problem_id"] = problem_id
    values["review_of_problem_id"] = (reviews or Snapshot(conn, today())).review_of(problem_id, values["date"])
    attempt_id = queries.add_attempt(conn, values, entry_method="sync")
    syncing.set_status(conn, item["id"], "confirmed")
    return {"attempt": attempt_id, "problem": problem_id if added else None, "hints": hints,
            "problem_id": problem_id, "completes": values["review_of_problem_id"]}, {}


# "auto" saves each item from its verdict: solved alone if accepted, otherwise not solved.
BATCH_ACTIONS = (c.SOLVED_ALONE, c.SOLVED_WITH_HINTS, c.SOLVED_AFTER_SOLUTION, c.NOT_SOLVED, "dismiss", "auto")


@bp.post("/sync/items/batch")
def batch_sync_items():
    """Save or dismiss several selected items at once, with Undo (R-33).

    Items are saved oldest first, as they would be one by one. An item the action does
    not fit stays on the list, and the message says why: a new problem that still needs
    its level or patterns, a revealed hint (for solved alone), or an accepted submission
    (for not solved). Auto-classify ("auto") is the user's choice to save each accepted
    item as solved alone and each other one as not solved.
    """
    conn = get_db()
    action = request.form.get("action", "")
    ids = {int(i) for i in request.form.getlist("item") if is_whole(i)}
    shown = {item["id"]: item for item in syncing.pending_items(conn)}
    picked = sorted((shown[i] for i in ids if i in shown), key=lambda it: (it["date"], it["id"]))
    if not picked:
        flash("Select one or more items first.")
        return back_to_sync()
    if action not in BATCH_ACTIONS:
        flash("Choose what happened for the selected items.")
        return back_to_sync()

    names = {p["name"]: p["category"] for p in queries.patterns(conn)}
    # Which due review an attempt completes depends on the reviews due now and the siblings
    # suggested for them, which change only when a saved attempt completes a review, lands
    # on a problem that was due, or lands on a suggested sibling (even before its review is
    # due, which stops it being a sibling); the picture is read once and again only then.
    reviews = Snapshot(conn, today())
    siblings = reviews.reserved()
    done = {"items": [], "attempts": [], "problems": [], "hints": []}
    skipped = {}
    saved_as = {}
    for listed in picked:
        item = syncing.get_item(conn, listed["id"])  # An earlier item may have just added its problem.
        if action == "dismiss":
            syncing.set_status(conn, item["id"], "dismissed")
            done["items"].append(item["id"])
            saved_as["dismiss"] = saved_as.get("dismiss", 0) + 1
            continue
        outcome = batch_outcome(action, item["accepted"])
        hint = bool(item["problem_id"]) and queries.unused_hint(conn, item["problem_id"])
        details = None if item["problem_id"] else new_problem_details(item["site"], item, sorted(names))
        reason = batch_skip(outcome, item["accepted"], hint,
                            bool(details) and (not details["difficulty"] or not details["patterns"]))
        if reason is None:
            added, errors = confirm_sync_item(conn, item, outcome, details,
                                              details["difficulty"] if details else None,
                                              details["patterns"] if details else [], names, hint, reviews)
            reason = "details" if errors else None
        if reason:
            skipped[reason] = skipped.get(reason, 0) + 1
            continue
        if added["completes"] or added["problem_id"] in reviews.due_now or added["problem_id"] in siblings:
            reviews = Snapshot(conn, today())
            siblings = reviews.reserved()
        done["items"].append(item["id"])
        saved_as[outcome] = saved_as.get(outcome, 0) + 1
        done["attempts"].append(added["attempt"])
        done["hints"] += added["hints"]
        if added["problem"]:
            done["problems"].append(added["problem"])

    if done["items"]:
        batch_id = syncing.record_batch(conn, done, today())
        flash(batch_message(action, saved_as, OUTCOME_LABELS), f"undo-batch:{batch_id}")
    left = skip_message(skipped)
    if left:
        flash(left)
    return back_to_sync()


@bp.post("/sync/batches/<int:batch_id>/undo")
def undo_sync_batch(batch_id):
    """Put a batch's items back on the list (R-33)."""
    back = syncing.undo_batch(get_db(), batch_id, today())
    if back is None:
        flash("That can no longer be undone.")
    else:
        flash(f"Put {back} {'item' if back == 1 else 'items'} back on the list.")
    return redirect(url_for("main.sync_page"))


def sync_item_page(item, details, patterns, hint, chosen, form, errors, status=200):
    return render_template(
        "sync_item.html", item=item, details=details, patterns=patterns, hint=hint, chosen=chosen, form=form,
        errors=errors, levels=c.LEVELS, choices=outcome_choices(item["accepted"]), outcome_labels=OUTCOME_LABELS,
        outcome_definitions=OUTCOME_DEFINITIONS, sites=SITES, leetcode_notice=LEETCODE_NOTICE,
        back=sync_filters(), back_url=sync_page_url(),
    ), status


@bp.app_template_filter("signed")
def signed_filter(change):
    """A rating change with its sign, such as +162 or −87."""
    if change is None:
        return ""
    return f"+{change}" if change > 0 else ("−" + str(-change) if change < 0 else "0")


def rating_change_label(row):
    """How a contest changed the rating, as in 1602 → 1764 (+162)."""
    if row.get("old_rating") is None:
        return str(row["rating"])
    return f"{row['old_rating']} → {row['rating']} ({signed_filter(row['change'])})"


def rating_chart(rows, width=640, height=220, left=48, right=16, top=14, bottom=34):
    """Positions for a site's rating line on a time scale: each contest sits at its date.

    This is the whole history, drawn without JavaScript; js/rating_chart.js redraws it
    from the same rows so the time axis can be zoomed and panned.
    """
    if len(rows) < 2:
        return None
    days = [date.fromisoformat(r["date"]).toordinal() for r in rows]
    pad_days = max((days[-1] - days[0]) * 0.02, 3)
    start, end = days[0] - pad_days, days[-1] + pad_days
    low, high = min(r["rating"] for r in rows), max(r["rating"] for r in rows)
    span = max(high - low, 1)

    def x(day):
        return round(left + (width - left - right) * (day - start) / (end - start), 1)

    def y(rating):
        return round(top + (height - top - bottom) * (1 - (rating - low) / span), 1)

    dots = [{"x": x(d), "y": y(r["rating"]), "date": r["date"], "rating": r["rating"], "contest": r["contest"],
             "change": rating_change_label(r)} for d, r in zip(days, rows)]
    years = range(date.fromordinal(days[0]).year + 1, date.fromordinal(days[-1]).year + 1)
    return {
        "width": width, "height": height, "dots": dots,
        "line": " ".join(f"{d['x']},{d['y']}" for d in dots),
        "guides": [{"value": v, "y": y(v)} for v in sorted({low, high})],
        "ticks": [{"label": str(year), "x": x(date(year, 1, 1).toordinal())} for year in years],
        "left": left, "right": width - right, "axis": height - bottom, "first": rows[0]["date"], "last": rows[-1]["date"],
    }

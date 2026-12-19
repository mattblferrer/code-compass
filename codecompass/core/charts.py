"""Where each point of the score and rating charts goes (R-10, R-34, R-48).

Every function returns positions in the chart's own units, which the templates draw as SVG, or
None when there are too few points for a line.
"""
from datetime import date

from . import constants as c
from .sync import rating_change_label

# The scores marked by a guide line: the ends of the scale, and where the expected level changes.
SCORE_GUIDES = (0, 40, 70, 100)


def score_bands(scores):
    """The parts of the dashboard's patterns bar, weakest first: {"id", "label", "count", "share"},
    the share a percentage of every pattern. `scores` has None for a pattern with no score."""
    scored = [s for s in scores if s is not None]
    counts = (("weak", f"Under {c.LOW_SCORE}", sum(s < c.LOW_SCORE for s in scored)),
              ("developing", f"{c.LOW_SCORE} to {c.STRONG_SCORE - 1}",
               sum(c.LOW_SCORE <= s < c.STRONG_SCORE for s in scored)),
              ("strong", f"{c.STRONG_SCORE} or more", sum(s >= c.STRONG_SCORE for s in scored)),
              ("none", "No score yet", len(scores) - len(scored)))
    return [{"id": band, "label": label, "count": n, "share": round(100 * n / len(scores), 2) if scores else 0}
            for band, label, n in counts]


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
            "guides": [{"value": v, "y": y(v)} for v in SCORE_GUIDES], "first": days[0], "last": days[-1],
            "axis": height - bottom}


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
        "guides": [{"value": v, "y": y(v)} for v in SCORE_GUIDES],
        "left": pad,
        "right": width - pad,
        "first": points[0]["date"],
        "last": points[-1]["date"],
    }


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
        "left": left, "right": width - right, "axis": height - bottom,
        "first": rows[0]["date"], "last": rows[-1]["date"],
    }

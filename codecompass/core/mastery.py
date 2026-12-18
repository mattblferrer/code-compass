"""Mastery score for one pattern (R-09, R-10). See docs/rules.md."""
from . import constants as c
from .dates import days_between


def fade(days):
    return 0.5 ** (days / c.FADE_HALF_LIFE_DAYS)


def expected_level_index(score):
    for floor, index in c.EXPECTED_LEVEL_FLOORS:
        if score >= floor:
            return index
    return 0


def _after(score, previous, attempt, tier):
    """The score just after an attempt, from the score just after the one on the date `previous`
    (None before the first)."""
    if previous is not None:
        score *= fade(days_between(previous, attempt["date"]))
    level = c.LEVELS.index(attempt["difficulty"])
    stretch = max(0, level - expected_level_index(score))
    target = 100 * c.OUTCOME_VALUE[attempt["outcome"]]
    if target >= score:
        rate = min(c.RATE_UP[tier] + c.STRETCH_BONUS * stretch, c.MAX_RATE_UP)
    else:
        rate = c.RATE_DOWN_STRETCH if stretch else c.RATE_DOWN
    return score + rate * (target - score)


def _on(score, previous, day):
    """The score shown on `day`, faded since the latest attempt."""
    return round(score * fade(days_between(previous, day)), 2)


def raw_score(attempts, tier, today):
    """Score from 0 to 100 for attempts given oldest first, in logged order.

    Each attempt is a dict with "date", "difficulty", and "outcome".
    """
    score, previous = 0.0, None
    for attempt in attempts:
        score = _after(score, previous, attempt, tier)
        previous = attempt["date"]
    return 0.0 if previous is None else _on(score, previous, today)


def pattern_score(attempts, tier, today):
    """The score, or None when the pattern shows "not enough data"."""
    if len(attempts) < c.MIN_ATTEMPTS:
        return None
    return raw_score(attempts, tier, today)


def score_series(attempts, tier, days):
    """pattern_score on each of `days`, oldest first, from the attempts made by then. One pass
    over the attempts serves every day, rather than scoring from the start for each."""
    scores, score, previous, count = [], 0.0, None, 0
    for day in days:
        while count < len(attempts) and attempts[count]["date"] <= day:
            score = _after(score, previous, attempts[count], tier)
            previous = attempts[count]["date"]
            count += 1
        scores.append(_on(score, previous, day) if count >= c.MIN_ATTEMPTS else None)
    return scores

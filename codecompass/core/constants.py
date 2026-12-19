"""Tunable values for the rules in docs/rules.md.

Change a value here, rerun tests/data/generate_reference.py with the same
change, and update the affected tests.
"""

# Outcomes and difficulty levels, as stored in the database.
SOLVED_ALONE = "solved_alone"
SOLVED_WITH_HINTS = "solved_with_hints"
SOLVED_AFTER_SOLUTION = "solved_after_solution"
NOT_SOLVED = "not_solved"
OUTCOMES = (SOLVED_ALONE, SOLVED_WITH_HINTS, SOLVED_AFTER_SOLUTION, NOT_SOLVED)

LEVELS = ("easy", "medium", "hard", "very hard")
VERY_HARD = "very hard"

# Mastery score (R-09, R-10)
OUTCOME_VALUE = {
    SOLVED_ALONE: 1.0,
    SOLVED_WITH_HINTS: 0.5,
    SOLVED_AFTER_SOLUTION: 0.2,
    NOT_SOLVED: 0.0,
}
RATE_UP = {"narrow": 0.4, "normal": 0.3, "broad": 0.2}
STRETCH_BONUS = 0.1
MAX_RATE_UP = 0.5
RATE_DOWN = 0.2
RATE_DOWN_STRETCH = 0.1
FADE_HALF_LIFE_DAYS = 60
MIN_ATTEMPTS = 3
# Expected difficulty by score: (lowest score, level index), highest first.
EXPECTED_LEVEL_FLOORS = ((90, 3), (70, 2), (40, 1), (0, 0))

# Review intervals (R-12)
FIRST_INTERVAL_DAYS = {
    SOLVED_ALONE: 14,
    SOLVED_WITH_HINTS: 10,
    SOLVED_AFTER_SOLUTION: 7,
    NOT_SOLVED: 7,
}
# A due review of a problem last attempted more than this many days ago is held back
# while any more recent review is due (R-12).
STALE_REVIEW_DAYS = 180

# Recommendations (R-13, R-15, R-29, R-32)
LIST_SIZE = 5
MAX_REVIEW_SLOTS = 3
MAX_TARGET_SLOTS = 2
MAX_UNSCORED_SLOTS = 1
FOCUS_WINDOW_DAYS = 14
NOT_NOW_DAYS = 7
LEVEL_WINDOW = 10
LEVEL_STEP_WINDOW = 5
LEVEL_STEP_COUNT = 3

# Difficulty levels from site ratings (R-01): (lowest rating, level), highest first.
CODEFORCES_LEVEL_FLOORS = ((2100, "very hard"), (1600, "hard"), (1200, "medium"))
ATCODER_LEVEL_FLOORS = ((2000, "very hard"), (1200, "hard"), (400, "medium"))
# Project Euler's difficulty rating, a percentage, split into quarters of its problems.
PROJECT_EULER_LEVEL_FLOORS = ((76, "very hard"), (51, "hard"), (26, "medium"))
# CryptoHack's points (R-64): 1 to 30 easy, 35 to 60 medium, 65 to 100 hard, more than 100 very hard.
CRYPTOHACK_LEVEL_FLOORS = ((101, "very hard"), (61, "hard"), (31, "medium"))

# How long a deleted attempt or interview can be restored with Undo, in days.
UNDO_DAYS = 1

# Review queue (R-42): how many days ahead the upcoming reviews reach.
QUEUE_DAYS = 30

# Weekly goal (R-43): the largest number of problems solved a week a goal can ask for.
MAX_WEEKLY_GOAL = 100

# Problem notes (R-45): the longest note, link, and link label kept.
MAX_NOTE_LENGTH = 20000
MAX_LINK_LENGTH = 2000
MAX_LINK_LABEL = 200

# The largest whole number every database column can hold (PostgreSQL's INTEGER, in hosted
# mode). A time in seconds or a rating past it is not a real one, so it is refused, not stored.
MAX_STORED_NUMBER = 2**31 - 1

# Pattern guides (R-59): the most curated guides one pattern lists, tricks included.
MAX_GUIDES_PER_PATTERN = 6

# Progress page (R-48): the span risers and fallers are measured over, and how many of each.
MOVERS_DAYS = 30
MOVERS_SHOWN = 3
# The span of the change shown beside each pattern's current score.
RECENT_DAYS = 14

# Dashboard (R-18): how many of the weakest patterns it picks out, the score under which one is
# colored in the list of all patterns, and the score from which one counts as strong in the bar
# above that list. None of them affects scores or recommendations.
WEAKEST_SHOWN = 3
LOW_SCORE = 40
STRONG_SCORE = 70

# Interview prep plan (R-44), provisional: patterns a day, the weakest patterns used when an
# interview names none, and the problems-a-day target an interview starts with.
PLAN_PATTERNS_PER_DAY = 2
PLAN_WEAKEST = 4
PLAN_DAILY_DEFAULT = 3
PLAN_DAILY_MAX = 20

# Company presets (R-60), provisional: the fewest problems in a company's all-time list for it to
# get a preset (applied when companies.csv is built), and the most patterns a preset fills in
# and the smallest share, in percent, a pattern needs to be one of them (applied as the app reads it).
COMPANY_MIN_PROBLEMS = 25
COMPANY_PRESET_MAX = 6
COMPANY_PRESET_MIN_SHARE = 5

# History calendar (R-40): the fewest problems solved in a day for each darker shade.
CALENDAR_SHADES = (1, 2, 4, 6)

# Sync (R-33). The first sync for a username reads its whole history. Later syncs reach
# back to the previous sync less SYNC_OVERLAP_HOURS, so submissions a source recorded
# late are still found; items already listed are never listed twice.
SYNC_OVERLAP_HOURS = 24

# Hosted mode (R-54), provisional: how long one step of a sync may run within a request, well
# under the host's request time limit.
SYNC_STEP_SECONDS = 8.0
# Seconds past a step's end before a step that stopped answering is given up, so another can run.
SYNC_LEASE_MARGIN_SECONDS = 30.0

# Hosted mode's account cap (R-51), provisional: the most accounts that can count toward it
# before new sign-ups are refused. CODECOMPASS_MAX_ACCOUNTS overrides it when the app starts.
# An account with no attempts, last seen INACTIVE_ACCOUNT_DAYS or more days ago, does not count.
MAX_ACCOUNTS = 50
INACTIVE_ACCOUNT_DAYS = 30

# Hosted mode's sessions (R-51): a session ends after SESSION_DAYS without use (provisional),
# and its last use is written down at most every TOUCH_SECONDS.
SESSION_DAYS = 30
TOUCH_SECONDS = 3600

# Hosted mode (R-53), provisional: a browser that signed in to a username account with its
# password is trusted for that account for TRUSTED_BROWSER_DAYS after its latest sign-in, so
# others' wrong guesses (PASSWORD_TRY_LIMIT) never lock it out. It remembers this many accounts.
TRUSTED_BROWSER_DAYS = 30
TRUSTED_BROWSER_ACCOUNTS = 5

# Hosted mode: the longest a lookup (R-35) waits for its site's turn among every account's requests.
LOOKUP_WAIT_SECONDS = 10.0

# The most attempts the History page lists at once, and the most matches the problem search shows.
HISTORY_LIMIT = 200
SEARCH_LIMIT = 12

# Hosted mode's limits (R-53), provisional: sign-ins per address, and backup or CSV uploads
# and sync starts per account, in each window of LIMIT_WINDOW_SECONDS.
LIMIT_WINDOW_SECONDS = 600
SIGNIN_LIMIT = 20
UPLOAD_LIMIT = 10
SYNC_START_LIMIT = 10
# Password tries per username in each window, from any address, so spreading guesses across
# addresses does not get around SIGNIN_LIMIT.
PASSWORD_TRY_LIMIT = 10

# Username and password sign-in in hosted mode (R-51), provisional. No rules on which kinds of
# characters a password must have: length is what makes it hard to guess.
USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 30
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 256

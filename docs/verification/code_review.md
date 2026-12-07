# Code review and AI mistakes log

This page records the reviews of the changes the AI wrote, for the plan item "review each change for date and time zone bugs, outgoing requests (R-03), CDN links (R-24), and one shared validator for the form and CSV; log any mistakes the AI made." Each review covers the commits since the one before, and the AI mistakes log at the end runs across all of them.

## First review

- **Date:** 2026-11-11
- **Changes reviewed:** every commit after `293eff8`, from `a582379` (catalog sources) to `c948bfb` (code review fixes)
- **Method:** an automated code review of that range, which reported 10 findings, followed by the four checks below, made by searching the code and reading each match
- **Tests:** 334 passing after the fixes

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched for every clock read (`date.today`, `datetime.now`, `time.time`, `fromtimestamp`, SQL `'now'`) and every date in the JavaScript | Pass. `core/` never reads the clock; it imports only `date` and `timedelta` and takes "today" as an argument. The current date and time are read only in `views.py` (`today`, `now_seconds`, `local_date`) and in the `demo` command. Synced submission times become local dates in `views.local_date`; the last sync time is stored in UTC and shown in local time. The .ics export uses all-day dates, so it has no time zone. The rating chart reads and writes its dates in UTC on both sides, so it cannot shift a day. |
| Outgoing requests (R-03) | Searched for `urllib`, `urlopen`, `http.client`, `requests`, and `socket`, and for `fetch(` in the JavaScript | Pass after one fix. Only `codecompass/remote.py` makes requests, called only by the lookup (`/problems/new?lookup=1`) and by a sync (`POST /sync`). The JavaScript fetches only this app's own routes. Every URL in `remote.py` is in the source table in `docs/rules.md`. **Fixed:** urllib followed redirects to any host, so a redirect could reach a source not on the list; redirects are now followed only within the same host (`remote.SameHostRedirects`, with a test). |
| CDN links (R-24) | Searched templates and CSS for external `src`, `href` on `script`, `link`, `img`, and `iframe`, `url(`, and `@import`, and listed `codecompass/static` | Pass. Every script and stylesheet is served from `codecompass/static` (one stylesheet, five scripts), fonts are system fonts, and the only external URLs are links to problems and site profiles, which the user opens. |
| One shared validator (R-05, R-20) | Listed every write to `attempts` and `problems` and every caller of the validators | Pass after one fix. The logging form, attempt edits, CSV import, and sync confirmation all use `validate_attempt`, and custom problems from the form, CSV import, and sync all use `validate_problem`. The only other writes are the catalog load, the demo data, and Undo, which restores a row that was validated when it was saved. **Fixed in `c948bfb`:** CSV import did not apply the hint rule (R-27) that the form applies. |

## Second review

- **Date:** 2026-11-11
- **Changes reviewed:** the 23 commits after `f81bb3e`, from `73ac2af` (measured checks) to `deae70e` (filters folded on phones): 66 files and about 6,200 changed lines. They added the redesign and branding, sync of the whole history with progress, batch actions and auto-classify, the 180-day review rule, delete all data (R-39), the History calendar (R-40), the reviews setting (R-41), filters, sorting, and settings autosave.
- **Method:** an automated code review of that range, which reported 10 findings; the AI checked each against the code before reporting it, and the author chose how to handle each. The four checks below were then repeated by searching the code and reading each match.
- **Tests:** 411 passing after the fixes, in `63fccfd` (bugs and R-41) and `bf2b1f1` (speed and structure)

### Findings

| # | Finding | Decision | Fix |
| --- | --- | --- | --- |
| 1 | The log form's in-browser checks did not match `validate_attempt`: they blocked an empty date, which the server takes as today, and minutes such as "5." that the server reads, against the one-validator rule (R-05). | Fix | The checks follow the server's rules exactly (`63fccfd`). |
| 2 | Adding `reviews_on` to an older settings table took three separate steps, so an interruption could lose saved settings or stop the app starting. | Fix | One transaction, and a half-done rebuild is finished on the next start (`63fccfd`). |
| 3 | A background sync that hit an unexpected error dropped the results of sites that had finished, and a new sync dropped a finished sync's unseen results. | Fix | Both are kept and shown (`63fccfd`). |
| 4 | With the page cap removed, Codeforces paging had no guard, so an API that ignored the page offset would loop forever. | Fix | A page with nothing new stops the sync with an error (`63fccfd`). |
| 5 | The sync page ran several queries per waiting item, about 10,000 after a long first sync, and the dashboard loaded every item to count them. | Fix | One query for the list, two for hints and patterns, one count: 147 ms to 49 ms and 138 ms to 70 ms on 1,600 items (`bf2b1f1`). |
| 6 | With a sibling suggestion active, a batch rebuilt the whole review picture for every item. | Fix | Read once, and again only when a save changes what is due: 300 items, 1,371 ms to 865 ms (`bf2b1f1`). |
| 7 | History read every attempt three times per visit. | Fix | One read (`bf2b1f1`). |
| 8 | Batch rules and the interview countdown lived in `views.py`, against "logic lives in `core/`". | Fix | Plain functions with tests in `core/sync.py` and `core/dates.py` (`bf2b1f1`). |
| 9 | With reviews off, History still marked reviews and offered "Reviews only", against R-41. | Author chose to hide them | Hidden while reviews are off (`63fccfd`). |
| 10 | The Undo cutoff was written out in five places, and month names in two. | Fix | `undo_cutoff()` and one list (`bf2b1f1`). |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched again for every clock read in Python and JavaScript, and for every date the new scripts handle | Pass. `core/` still takes "today" as an argument, including the new `progress`, `ordering`, `filters`, and date wording. The clock is read only in `views.py`, the `demo` command, and the timer. The background sync takes "now" and the local-date function from the request that starts it. The calendar card, the chart cards, and the rating chart build dates in UTC on both sides; the sync progress shows months in local time, which is display only. |
| Outgoing requests (R-03) | Searched again for `urllib`, `urlopen`, `http.client`, `requests`, and `socket`, and for `fetch(` in the JavaScript | Pass. `remote.py` is still the only module that contacts another site; other matches only parse links. Every `fetch` in the new scripts (settings autosave, sync progress, problem search, log context) calls this app's own routes. |
| CDN links (R-24) | Searched templates and CSS again for external `src`, `href`, `url(`, and `@import`, and listed `codecompass/static` | Pass. The new scripts and `favicon.svg` are served from `codecompass/static`, the header's contour lines are an inline SVG in the stylesheet, and fonts are still system fonts (Bahnschrift, or DIN Alternate on Apple). |
| One shared validator (R-05, R-20) | Listed every write to `attempts` and `problems` again, and every caller of the validators | Pass after finding 1. Single confirms, batch saves, and auto-classify all go through `confirm_sync_item`, which uses `validate_attempt` and `validate_problem`; settings autosave uses `validate_settings`, as the Save button does. The other writes are still the catalog load, the demo data, and Undo, which only removes a batch's rows or puts back what was there. |

## Third review

- **Date:** 2026-11-12
- **Changes reviewed:** the 13 commits after `deae70e`, from `63fccfd` (the second review's fixes) to `6931b2d` (header and plan chips): the second review's fixes, the R-16 and R-29 tests, and the review queue, weekly goal, prep plan, problem notes, backup and restore, keyboard shortcuts, Progress page, and time per pattern (R-42 to R-49).
- **Method:** an automated code review of that range, which reported 10 findings; the AI checked each against the code, found an eleventh of its own while doing so, and the author chose to fix all of them. The four checks below were repeated by searching the code.
- **Tests:** 467 passing after the fixes

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | A batch rebuilt its picture of due reviews only after a review was completed or a due problem was saved, so a save on a suggested sibling before its review was due left the sibling suggested, and a later item on it in the same batch was wrongly saved as completing the review. | The picture is also rebuilt after a save on a suggested sibling, so a batch credits reviews as single confirms do. |
| 2 | Notes and links were deleted with their problem: a catalog update dropping a problem never attempted, or undoing a sync batch that added a problem, removed the user's notes on it. | A problem with notes or links is kept as one with attempts is. |
| 3 | A note's last edits were lost when the page was left within 0.7 s of typing. | Leaving the page sends a waiting edit. |
| 4 | `str.isdigit()` passes digits such as "²" that `int()` refuses, so the weekly goal and daily target could fail with an error page. | Only ASCII digits are accepted, and the usual message shows. |
| 5 | Restoring a backup kept the backup's old catalog, reserve, and patterns until the app restarted. | Restore loads them at once, as an app start does. |
| 6 | When a background sync stopped unexpectedly, other sites' own errors (unknown user, refused) became "could not reach", and sites that never ran were reported as failed to connect. | Each site keeps its own error and username; a site the sync stopped on says so. |
| 7 | Notes were sent with `keepalive`, which browsers cap at 64 KB, so a long note in non-Latin text could never save. | `keepalive` is used only when leaving the page, and only when the note fits. |
| 8 | A past interview's prep plan said "The interview is today". | It says the interview has passed. |
| 9 | The forms typed in the weekly goal's and daily target's limits instead of reading the constants. | They read `core/constants.py`. |
| 10 | The weekly-points loop existed twice, `Snapshot.review_attempts` was unused, and the calendar scanned every day for each week. | One `weekly_days` helper, the unused method removed, and each week summed from its 7 days. |
| 11 | The AI's helper for adding requirements set the in-scope range to the last requirement added, not the highest, so the PRD and CLAUDE.md said R-01 to R-46 and the rows R-42 to R-49 were out of order. | R-01 to R-49 in both, rows in numeric order. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched the changed files for clock reads | Pass. The clock is read only in `views.py`; the prep plan, weekly goal, time per pattern, and score charts take dates as arguments. |
| Outgoing requests (R-03) | Searched the changed files for request code and `fetch(` | Pass. Only `remote.py` contacts other sites; the new scripts fetch only this app's routes. A problem's links are only opened by the user. |
| CDN links (R-24) | Searched the changed templates and styles for external scripts, styles, and images | Pass. None were added. |
| One shared validator (R-05) | Listed the new writes and their validators | Pass. Notes use `validate_note`, links `validate_link`, and interviews, with their daily target, `validate_interview`; restore replaces the whole database after checking the file. |

## Security review

The security review of hosted mode (R-53) is in [security_review.md](security_review.md).

## Fourth review

- **Date:** 2026-11-22
- **Changes reviewed:** the 10 commits after `e0b8507`, from `1abe70f` (hosted mode) to `a4646d2` (phone layouts): hosted mode on Vercel and Neon (R-50 to R-56) and the security review's fixes, the landing page and getting-started panel (R-57), the help guide (R-58), pattern guides (R-59), the shorter header, and two rounds of fixes from a UI review: 89 files and about 6,000 changed lines, data files included.
- **Method:** an automated code review of that range, which reported 10 findings; the AI checked each against the code, and the author chose to fix all of them, picking the approach for findings 6 and 8. The four checks below were repeated by searching the code. The hosted-mode tests ran against a local PostgreSQL server.
- **Tests:** 496 passing in local mode and 529 in hosted mode after the fixes, in `6ff82d4`. The new tests for findings 3, 4, and 6 were checked to fail without their fixes.

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | Hosted sign-in always landed on the dashboard: `start_session` cleared the session before the page asked for was read from it. | The page is read first. |
| 2 | Loading the demo into a hosted account checked only for attempts, then deleted the account's custom problems (with their notes and links) and pattern goals, and numbered attempts from 1 again, which could clash with undo records. | The demo loads only into an account with nothing of its own. |
| 3 | While a hosted sync ran, the step each open page sends every second counted as saving something new, so Undo for deleting all data or a restore ended within a second; and the running sync went on writing into the cleared account. | Sync steps leave Undo alone, and clearing an account stops its sync. |
| 4 | In hosted mode the form-token check read a restore's upload under the app's 5 MB limit, before restore raised it to 100 MB. Vercel's own 4.5 MB limit applies first, so this could not happen there. | Restore's limit applies before the token is read. |
| 5 | Two hosted instances starting at once after a catalog change could both load it, and the second failed on the shared problems the first had just added. | A lock held for the whole check and load; the second waits, then skips. |
| 6 | A hosted backup, and the copy kept for Undo, dropped a custom problem's link when the shared catalog later gained a problem with the same link, since a backup holds each link once. | Author's choice: the backup writes the custom problem as that catalog problem, as local mode merges them, with its attempts and links; two notes on them are joined. |
| 7 | Hosted lookups (R-35) were spaced only within one app instance, not across accounts as sync steps are (R-54). | Lookups take turns through the shared site clock and say the site is busy if its turn is more than 10 seconds away. |
| 8 | `requirements.txt` gave local installs the hosted-only libraries, against CLAUDE.md. | Author's choice: `requirements-local.txt` lists only Flask; `requirements.txt` stays as Vercel's file. |
| 9 | An account's first day was the server's date, against the rule that the route layer resolves "today". It shows only in the maintainer's account list. | The route passes the user's date. |
| 10 | `pg.py` listed a `sync_jobs` table that does not exist (the table is `sync_job`). | Removed. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched for every clock read | Pass after finding 9. `core/` never reads the clock. Besides `views.py`, the clock is read for session and rate-limit timestamps (`auth.py`, `limits.py`) and in the `demo` command. |
| Outgoing requests (R-03) | Searched for request code and `fetch(` | Pass. Only `remote.py` (sync and lookup) and `auth.py` (GitHub sign-in, R-51) contact other sites; `scripts/check_resource_links.py` runs only by hand and is never imported. The JavaScript fetches only this app's routes, and pattern guides are links the user opens. |
| CDN links (R-24) | Searched templates and styles for external scripts, styles, images, `url(`, and `@import` | Pass. None; the only outside addresses are guide and problem links. |
| One shared validator (R-05) | Listed every write to attempts, problems, and links and their validators | Pass. The form, edits, CSV import, and sync share `validate_attempt` and `validate_problem`; pattern links use the same `validate_link` as problem links, and a backup keeps only web links in both. |

## Fifth review

- **Date:** 2026-11-23
- **Changes reviewed:** the 9 commits after v0.3.0, from `6a00884` (tests on GitHub Actions) to `8dd346d` (smaller, gzipped backups): CI in both modes, Python 3.14 for Vercel, stopping a local sync when the data changes, the accessibility pass, mastered patterns last, Practice next following the prep plan near an interview (R-15, R-44), the streak rule (R-30), and backups that keep only the problems they use (R-46): 33 files and about 700 changed lines, data files included.
- **Method:** an automated code review of that range, which reported 5 findings; the AI checked each against the code, and the author chose to fix all of them, picking the approach for finding 2. The four checks below were repeated by searching the code. The hosted-mode tests ran against a local PostgreSQL server.
- **Tests:** 550 passing in local mode and 578 in hosted mode after the fixes, in `6527b98`. The new tests for all five findings were checked to fail without their fixes.

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | A prep plan page used only its own interview's patterns, while Practice next joined those of every interview on the same date, so the plan and the list disagreed (R-44). | Interviews on the same date share one plan, and its page names the others. |
| 2 | The plan was rebuilt from today on every visit, so today's row was always the 2 weakest patterns: the rotation the page showed for later days never came, and the day before the interview was never the mixed review. | Author's choice: days are counted back from the interview, so each date keeps its patterns and the day before is always the mixed review. rules.md and R-44 updated. |
| 3 | Without the sync page's script, the sync ran inside the request without being registered, so deleting, restoring, or Undo could not stop it and its results could land in the changed data. | It runs as a registered job within the request. |
| 4 | A stopped local sync still counted as running until its requests returned, so "A sync is already running." blocked a fresh sync of the changed data. | Stopping a sync frees its place. |
| 5 | An interview with no patterns could get advanced patterns in its plan because a different interview was in focus. | A plan counts only its own interviews' patterns as active. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched for every clock read | Pass. `core/` never reads the clock. Besides `views.py`, the clock is read for session and rate-limit timestamps (`auth.py`, `limits.py`) and in the `demo` command, as before. |
| Outgoing requests (R-03) | Searched for request code and `fetch(` | Pass. Only `remote.py` contacts practice sites and `auth.py` GitHub; the JavaScript fetches only this app's routes. `restore_gzip.js` compresses in the browser and sends nothing itself. |
| CDN links (R-24) | Searched templates and styles for external scripts, styles, images, `url(`, and `@import` | Pass. None. |
| One shared validator (R-05) | Listed the callers of `validate_attempt` and `validate_problem` | Pass. The form, edits, CSV import, and sync still share them. |

## Sixth review

- **Date:** 2026-11-27
- **Changes reviewed:** the 5 commits after the fifth review's record (`2ff00d1`), from `0a66f2e` (company presets in the docs) to `a443506` (hiding unsolved problems' details): company pattern presets (R-60), Google and username-and-password sign-in (R-51), decoding Vercel's still-encoded paths (R-50), and hiding details until solved (R-61): 49 files and about 5,700 changed lines, of which 2,530 are the generated `companies.csv`.
- **Method:** the AI read the whole diff by hand and checked each finding against the code; the shipped presets were loaded to confirm that every company with shares has a preset and every alias resolves, and the shared PostgreSQL schema was run three times on an empty database to confirm that rerunning it adds no second index or constraint. The author chose to fix all four findings and to keep the per-username limit on password tries, which lets anyone lock a username account out for a while but keeps guesses spread across addresses from getting around the limit. The four checks below were repeated by searching the code.
- **Tests:** 605 passing in local mode and 651 in hosted mode after the fixes. The new tests for all four findings were checked to fail without their fixes.

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | Google accounts are named by their Google name, which is not unique, so two Google accounts with the same name (or two with none, both "Google account") looked the same in `flask accounts`, and `accounts delete` could not remove either, since `--method google` still matched both. | The list shows each account's id, and `accounts delete` takes `--id`; when a name is still shared, the message names each account's id and way of signing in. |
| 2 | The log form said hidden details were hidden "as you chose on the dashboard", but the setting is on the settings page (R-61). | It names settings and links to the setting. |
| 3 | With neither GitHub nor Google set up, the sign-in page offered only "Sign in with a username", and its closing link to make an account showed only when one of them was set up. | The closing link is always shown. |
| 4 | The interview and help pages rebuilt the views of all 422 company presets on every visit. | Built once on first use and kept, like the presets themselves. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched the added lines for clock reads | Pass. None added; `core/` still never reads the clock, and new accounts take the user's date from `views.today()`. |
| Outgoing requests (R-03) | Searched the added lines for request code, `fetch(`, and addresses | Pass. Only `auth.py` contacts Google, while someone signs in with it: its endpoints are written out, so starting a sign-in sends nothing, and its keys are fetched to check the returned token. `build-companies` reads a local copy of the snapshot, and `company_preset.js` works from the page's own data. |
| CDN links (R-24) | Searched the added templates, styles, and scripts for outside addresses | Pass. None; the only new address in a page is the form target for Google's sign-in, allowed by the content policy. |
| One shared validator (R-05) | Listed the callers of `validate_attempt` and `validate_problem` | Pass. Unchanged. The new username and password checks are shared by sign-up and the password change. |

## Seventh review

- **Date:** 2026-11-29
- **Changes reviewed:** the whole codebase (`codecompass/`, `api/`, `scripts/`, `tests/`) as of `916260e`, reading most closely the one commit since the sixth review's record (`e245d34`): the account cap set at start and not counting inactive accounts (R-51).
- **Method:** a review agent read the code and reported nine findings, which the AI checked against the code before asking the author. The author chose to fix all nine. For finding 6, the fix the AI first offered (always letting a correct password through) would have made the limit useless; the AI caught this before writing it, and the author chose to trust the owner's browsers instead. Each new test was run against the code without its fix, to check that it fails for the reason it names; two did not at first (AI mistakes 75 and 76). The four checks below were repeated by searching the code.
- **Tests:** 611 passing in local mode and 667 in hosted mode after the fixes.

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | Counting accounts for the cap looked into each older account's schema in a second query, so deleting an account at that moment made the sign-up fail with a server error. | Deleting an account takes the sign-up lock, so it waits for a count in progress. |
| 2 | Typing `²` into a field read as a whole number (the log form's timer, a picked problem's id, a sync item's id, a Codeforces or CSES link or ID) caused a server error: `str.isdigit()` accepts it but `int()` does not. AI mistake 37 had fixed this in the validators but not in 8 other places. | One check, `is_whole` in `core/problem_refs.py` (1 to 18 ASCII digits), used everywhere. |
| 3 | A reply from Codeforces or AtCoder cut off or damaged on the way (a short read, a broken gzip body) escaped the lookup's error handling as a server error. | Reported as "Could not reach", like other failed requests. |
| 4 | In hosted mode, a sync step whose request was out while the user deleted all data or restored a backup still stored its results into the cleared account. AI mistake 45 had stopped later steps but not one already running. | Storing locks the account's sync record and stores nothing if it is gone; clearing the account deletes that record first, so the two cannot interleave. |
| 5 | In hosted mode, once the catalog gained the link of an account's custom problem, both rows matched the link: the sync page listed a waiting item twice, the count was one too high, and confirming could attach the attempt to the shared row. | Every lookup by link prefers the account's own problem, which its attempts use. |
| 6 | Anyone who knew a username could keep its owner from signing in, and from changing the password, by sending wrong guesses to fill the per-username limit (R-53). | Trusted browsers, described in `security_review.md` under "Later changes"; R-53 updated. |
| 7 | `CODECOMPASS_MAX_ACCOUNTS` was checked with `str.isdigit()`, so `²` stopped the app with a bare error instead of the intended message. | ASCII digits only. |
| 8 | The cap tests set the cap in `core/constants.py`, which `CODECOMPASS_MAX_ACCOUNTS` overrides, so the tests failed when the variable was set in the shell. | A fixture clears the variable for every test. |
| 9 | `SESSION_DAYS` and `TOUCH_SECONDS` were tunable values outside `core/constants.py`, against CLAUDE.md. | Moved there, with the new trusted-browser values. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched the changed lines for clock reads | Pass. `last_seen` and the inactive cutoff take the user's date from `views.today()`, and `core/` still never reads the clock. The account tool, run from the author's laptop, uses the laptop's date. |
| Outgoing requests (R-03) | Searched the changed lines for request code and addresses | Pass. None added; the lookup fix only widens which errors count as a failed request. |
| CDN links (R-24) | Searched the changed templates for outside addresses | Pass. None; the privacy notice gained only text. |
| One shared validator (R-05) | Listed the callers of `validate_attempt` and the whole-number checks | Pass. The form and CSV still share `validate_attempt`, which now uses `is_whole` like every other whole-number check. |

## Eighth review

- **Date:** 2026-12-01, with the fixes on 2026-12-02
- **Changes reviewed:** the whole codebase (`codecompass/`, `api/`, `scripts/`) as of `788da9e` (v0.7.0), which includes the one commit since the seventh review's record (`1794a00`): the beginner hint beside "Open problem" on the log page (R-27). A security review of the Google and username-and-password sign-in ran alongside it (`security_review.md`, "Review of the new sign-in methods").
- **Method:** a review agent read the code and reported ten findings, which the AI summarized for the author. The author chose to fix all ten, and the two from the security review. Each new test was run against the code without its fix, and each failed there. The four checks below were repeated by searching the changed lines.
- **Tests:** 615 passing in local mode and 676 in hosted mode after the fixes.

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | In hosted mode, changing a linked username while that site synced saved the old username's submissions and ratings under the new one, and marked the new one as synced, so its earlier history was never read. | A site whose username changed starts again for the new one. |
| 2 | In hosted mode, once the catalog gained the link of an account's custom problem, Practice next and sibling choice could offer the catalog's copy of a problem the user had already solved (R-13, R-14, R-28). The seventh review's finding 5 covered lookups by link, not these. | A problem with the link of an attempted one counts as attempted. |
| 3 | In the same case, CSV import could match a row to the catalog's copy, so importing an export again added every attempt a second time (R-19). | Import leaves out a shared problem whose link the account's own problem has. |
| 4 | The app asks Codeforces for gzip, but an error reply was read without unpacking it, so an unknown username or the API's request limit showed as "Could not reach Codeforces" (R-33). Whether Codeforces compresses its error replies was not checked; the fix holds either way. | Error replies are unpacked when compressed. |
| 5 | In hosted mode, a sync step from a second tab arriving after the sync had ended wrote the whole job back, which could show the results twice or replace a sync started meanwhile (R-54). | A step writes the job back only when it changed it, and otherwise only lets go of its lease. |
| 6 | In hosted mode, an AtCoder lookup whose difficulty request had to wait past the lookup's time threw away the title it had already read (R-35). | The wait is treated like a failed difficulty request: the title is kept and the user picks the level. |
| 7 | In hosted mode, a form posted after the session ended showed the raw text `{"error":"signed_out"}` (R-51). | It goes to sign in, and back to the page the form came from. Script requests still get the short reply; the script that swaps parts of a page goes to sign in too. The test that expected the raw reply was changed to match. |
| 8 | The guide link checker stopped with an error on some broken links (a dropped connection, a malformed reply or address), before printing its list. | Those count as broken links. There is no test, since no test may run the script (CLAUDE.md). |
| 9 | `LEASE_MARGIN`, `HISTORY_LIMIT`, and `SEARCH_LIMIT` were tunable values outside `core/constants.py`, against CLAUDE.md. | Moved there. |
| 10 | "Not now" from a review queue opened before the review was logged chose a sibling for a review no longer due, and an unknown id caused a server error (R-42). | A sibling is chosen only for a review due now. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched the changed lines for clock reads | Pass. None added; `core/` still never reads the clock. |
| Outgoing requests (R-03) | Searched the changed lines for request code and addresses | Pass. None added. The Google change only checks more of a token already received, and the link checker change only widens which errors it reports. |
| CDN links (R-24) | Searched the changed script and templates for outside addresses | Pass. None. |
| One shared validator (R-05) | Listed the callers of `validate_attempt` | Pass. Unchanged; CSV import still uses it after the matching fix. |

## Ninth review

- **Date:** 2026-12-07
- **Changes reviewed:** the commits since the eighth review's record (`f93bfc6`) up to `3d6428c`: HackerRank's Interview Preparation Kit (`0640801`), quant patterns with their own list and level (R-62, `d5a8f65`), the dashboard columns that scroll on their own (`388dfa7`, `fef7b1a`), and Project Euler in the catalog and reserve (`3d6428c`).
- **Method:** a review agent read the changes and reported six findings, which the AI checked against the code before asking the author. All six were real. For finding 1 the author chose a plan for each kind of pattern, and for finding 4 that the page takes over at a column's end; the author chose to fix the other four as well. Each new test was run against the code without its fix and failed for the reason it names. Finding 4 is in the stylesheet alone, so it was checked in the browser instead, from the top of the page. The four checks below were repeated by searching the changed lines.
- **Tests:** 649 passing in local mode and 710 in hosted mode after the fixes.

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | With quant patterns in use, an interview that names no patterns could leave Practice next without the interview's focus and target difficulty: its plan took the 4 weakest active patterns of both kinds, unscored quant patterns sort before scored or mastered coding ones, and the coding list keeps only coding patterns (R-44, R-62). Even an interview naming both kinds shared one daily rotation, so a day could hold only quant patterns. | Coding and quant patterns each have their own plan and rotation; with no patterns named, each takes its own 4 weakest. `docs/rules.md` updated. |
| 2 | Nigel Coldwell's puzzle 89 could not be found by its number, since its page carries a title after the number (`eightynineWarmCoffee`), so the log form offered a duplicate custom problem (R-38). | A Coldwell link that matches no stored link finds the stored puzzle with the same number. |
| 3 | Four OpenQuant questions whose names hold an apostrophe were not recognized as OpenQuant: their site showed as "openquant.co", and their ID or link, typed or copied with `%27`, found nothing (R-38). | OpenQuant names may hold an apostrophe, and `%27` is read as one. |
| 4 | Before the page was scrolled down to the board, the bottom of each dashboard column was below the window, and scrolling over a column never moved the page, so the end of either list could not be reached with the wheel over it. | At a column's end, scrolling passes on to the page. |
| 5 | Undoing "Not now" on a quant problem did not bring it back to the quant list until the page was reloaded. | The undo form refreshes the quant list too. |
| 6 | Coldwell page names were matched case-sensitively, unlike other sites, so `EightyEight` was not recognized (R-38). | Page names are read ignoring case. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched the changed lines for clock reads | Pass. None added; `core/` still never reads the clock. |
| Outgoing requests (R-03) | Searched the changed lines for request code and addresses | Pass. None added. The new sites are only recognized in links; the catalog data was gathered by hand-run scripts outside the app. |
| CDN links (R-24) | Searched the changed templates, scripts, and stylesheet for outside addresses | Pass. None. |
| One shared validator (R-05) | Listed the callers of `validate_attempt` | Pass. Unchanged; the log form and CSV import still share it. |

## Tenth review

- **Date:** 2026-12-07
- **Changes reviewed:** the commits since the ninth review's record (`ce4cc8b`) up to `5296286`: the installable app (R-63, `a684990`), the ignored local files (`d7b6fe8`), and the database work: the catalog kept in memory between requests and review schedules built in one pass (`d914abd`), hosted mode's connection pool (`2515ba8`), and the dashboard's hints read with one query (`5296286`).
- **Method:** an automated code review of that range reported seven findings, which the AI checked against the code before asking the author. Findings 1 to 3 were real, all in the database work, and the author chose to fix them. Findings 4 and 5 were real but minor, in the service worker, and the author chose to leave them. Two more concerned the working agreements: the new dependency, `psycopg-pool`, which the author had approved in the same session, and R-63's line in `docs/requirements.md`, which the author left as it was. Each new test was run against the code without its fix and failed. Finding 3 has no test, since Windows, where the tests run, cannot fork. The four checks below were repeated by searching the changed lines. The security review that ran alongside is in `security_review.md`.
- **Tests:** 660 passing in local mode and 724 in hosted mode after the fixes.

### Findings

| # | Finding | Fix |
| --- | --- | --- |
| 1 | Each hosted process held at most 5 database connections, while a sync step keeps its request's connection for up to 8 seconds as it waits on the sites. With 5 syncs running in one process, any other page waited 15 seconds for a connection and then failed. Before the pool, each request opened its own. | The pool holds up to 20; unused connections still close after 60 seconds. |
| 2 | A request reads the problems in two parts: the kept catalog and reserve, and the rest. A catalog load committed between the two reads could leave a problem it took out of the catalog in neither, and the dashboard then failed on it, where the single read before had been consistent. | The catalog is read first, so such a problem is in both; one the catalog gains between the reads is read on its own when asked for. |
| 3 | The pool kept the connection used at start open. A server that loads the app and then forks its workers (gunicorn's `--preload`, named in the hosted-mode proposal) would give every worker that one connection, so two accounts' queries could run on it at once (R-52). Vercel does not fork, so the live site was not affected. | Every pool is closed before a fork, so each worker opens its own. |
| 4 | When the service worker's cache is missing the offline page, the installed app shows the browser's own error page with an error in the console, instead of the offline page. | Left, as the author chose: without the cache there is no offline page to show either way. |
| 5 | A change to the offline page reaches installed apps only if `CACHE` in `service_worker.js` is changed with it, which the file's comment asks for but nothing checks. | Left, as the author chose. |

### Checks

| Check | How | Result |
| --- | --- | --- |
| Dates and time zones | Searched the changed lines for clock reads | Pass. None added; `core/` still never reads the clock. |
| Outgoing requests (R-03) | Searched the changed lines for request code and addresses | Pass. None added. The pool connects only to the app's own database, and the service worker handles only the site's own requests. |
| CDN links (R-24) | Searched the changed templates, scripts, and manifest for outside addresses | Pass. None; the icons, service worker, and offline page come from the app itself. |
| One shared validator (R-05) | Listed the callers of `validate_attempt` | Pass. Unchanged; the log form, CSV import, and sync still share it. |

## AI mistakes

Mistakes in work the AI produced, in the order they were found. "Found by" says whether a test, the AI's own check, the author, or the code review caught it.

| # | Date | Area | Mistake | Found by | Fix |
| --- | --- | --- | --- | --- | --- |
| 1 | 2026-11-10 | Catalog (R-01) | Titles were taken from the wrong field, giving "Fruits into Basket" for "Fruit Into Baskets" and 6 casing errors. | R-01 full check | Titles come from the source list (`3d7955e`). |
| 2 | 2026-11-10 | Reserve (R-37) | Tags drawn automatically from AtCoder editorials picked up noisy keywords, such as game words and "construct". | AI's sample check | Keyword list corrected in the drafting script, which is not in the repo, before the reserve was committed (`27bc2c6`). |
| 3 | 2026-11-10 | Reserve (R-37) | A half-applied edit left code evidence as a string, so it was read one character at a time. | AI's sample check | Fixed in the drafting script before the corrections were committed (`0ba14b5`). |
| 4 | 2026-11-10 | Undo (R-07) | The Undo button in the message did nothing: messages had `pointer-events: none`, which also broke the existing "not now" Undo. The AI first added a second toast instead of finding the cause. | Browser check | `.flash { pointer-events: auto }`, duplicate toast removed (`1bcd072`). |
| 5 | 2026-11-10 | CSV (R-19) | An export and re-import lost 4 rows whose `review_of` named a problem created further down the file. | Round-trip test | Import collects new problems first (`9d88229`). |
| 6 | 2026-11-10 | CSV (R-20) | Import ignored the `rating` column for new custom problems. | AI's check | Fixed (`9d88229`). |
| 7 | 2026-11-10 | Editing | Python edit scripts wrote a literal newline into `lineterminator="\n"` and a byte-order mark into `views.py`. | Tests | Rewritten with the Edit tool before commit (`9d88229`). |
| 8 | 2026-11-10 | Lookup (R-35) | An explicit `selected` on the default site option broke two picker tests. | Tests | Removed; the tests were not edited (`6fb83cd`). |
| 9 | 2026-11-11 | Sync (R-33) | The AI wrote a recorded "no such user" response for LeetCode before checking what LeetCode returns. A real check showed LeetCode and AtCoder return empty data for an unknown user. | AI's check | Invented response removed; the docs say unknown users cannot be detected there (`0a40143`). |
| 10 | 2026-11-11 | Sync (R-33) | Failed days before a later solve were listed as separate items to confirm. | Author | Folded into the solve; R-33 updated (`0a40143`). |
| 11 | 2026-11-11 | Ratings (R-34) | The rating chart spaced contests evenly, which misstates time. | Author | Time scale with zoom (`0a40143`). |
| 12 | 2026-11-11 | Picker (R-38) | A leftover "Other" site made logging a problem picked by title fail. | Code review | `c948bfb` |
| 13 | 2026-11-11 | CSV (R-20) | A row whose link matched nothing fell back to a title match, so it could land on another site's problem with the same title. | Code review | `c948bfb` |
| 14 | 2026-11-11 | CSV (R-20, R-27) | Import skipped the hint rule, against the rule that the form and CSV share validation. | Code review | `c948bfb` |
| 15 | 2026-11-11 | Sync (R-33) | AtCoder tasks shared by two contests got a second link and would become duplicate custom problems. The same bug had already been fixed for the reserve but was repeated in sync. | Code review | One link rule for all AtCoder links (`c948bfb`). |
| 16 | 2026-11-10 | Undo (R-07) | Restore did not check the 1-day window, and failed with an error page if the problem had been removed. | Code review | `c948bfb` |
| 17 | 2026-11-10 | Recommendations (R-32) | Target slots could show a very hard problem with the setting off. This followed the documented rule at the time; the author changed the rule. | Code review | Rule and docs changed (`c948bfb`). |
| 18 | 2026-11-10 to 11 | Performance | After the reserve was added, saving an attempt and CSV import and export loaded all 13,000+ problems. | Code review | Load only what is needed (`c948bfb`). |
| 19 | 2026-11-11 | Outgoing requests (R-03) | Redirects to another host were followed. | First review | Same-host redirects only (`f81bb3e`). |
| 20 | 2026-11-11 | Design (R-33, R-34) | The sync popover overflowed its card, and the chart's drag code overwrote its own animation handle and failed when pointer capture was refused. | Browser check | Fixed before commit (`8ab6836`). |
| 21 | 2026-11-11 | Branding | New class names `.mark` and `.days` were already in use, which shrank the logo and broke the countdown layout. | Browser check | Renamed before commit (`9f95819`). |
| 22 | 2026-11-11 | Layout | Several pages overflowed a phone's width: the calendar's hidden screen-reader text, the rating chart's caption, and a settings fieldset. | Browser check | Fixed before commit (`b2a636f`, `af59d13`). |
| 23 | 2026-11-11 | Sync progress (R-33) | The new progress list picked up the linked-accounts list's layout, putting site rows side by side. | Browser check | Fixed before commit (`e43a2b2`). |
| 24 | 2026-11-11 | Logging (R-05) | The log form's in-browser checks blocked saves the server accepts. | Second review | `63fccfd` |
| 25 | 2026-11-11 | Settings (R-41) | The settings table rebuild was not one transaction. | Second review | `63fccfd` |
| 26 | 2026-11-11 | Sync (R-33) | A crashed background sync dropped finished sites' results, and removing the page cap left Codeforces paging without a guard. | Second review | `63fccfd` |
| 27 | 2026-11-11 | Performance | The sync page, dashboard, batches, and History did far more database work than needed after a long first sync. | Second review | `bf2b1f1` |
| 28 | 2026-11-11 | Code rules | Batch rules and the countdown were put in `views.py`, and the Undo cutoff was copied five times. | Second review | `bf2b1f1` |
| 29 | 2026-11-11 | Reviews (R-41) | History still showed reviews while they were turned off. | Second review | `63fccfd` |
| 30 | 2026-11-11 | Sync (R-33) | The first two versions of the paging guard compared times, then submission IDs, and stopped good syncs, since both can arrive slightly out of order. | Tests | The guard stops only when a page has nothing new (`63fccfd`). |
| 31 | 2026-11-11 | Editing | An edit script named a set `seen`, hiding the progress counter of the same name (38 tests failed), and another wrote a literal newline inside a string in `db.py`. | Tests, AI's check | Fixed before commit (`63fccfd`). |
| 32 | 2026-11-12 | Sync (R-33) | A batch's review picture was not refreshed after a save on a suggested sibling, an edge the second review's speed fix introduced. | Third review | Refreshed then too. |
| 33 | 2026-11-12 | Notes (R-45) | Notes and links were deleted with a problem the catalog dropped or a batch Undo removed, and the last edits could be lost on leaving the page. | Third review | Kept with the problem; edits sent on leaving. |
| 34 | 2026-11-12 | Backup (R-46) | Restore did not reload the current catalog. | Third review | Loaded at once. |
| 35 | 2026-11-12 | Sync (R-33) | The second review's fix for a crashed sync reported every unfinished site as "could not reach", hiding their own errors; the first version of this fix also dropped the username from the message. | Third review, then a test | Each site keeps its error and username. |
| 36 | 2026-11-12 | Docs | The AI's helper for adding requirements set the in-scope range to the last one added (R-46), not the highest (R-49), and appended rows out of order. | AI's check during the review | Range and order fixed. |
| 37 | 2026-11-12 | Validation | `str.isdigit()` was used for whole numbers, and form limits were typed into templates. | Third review | ASCII digits only; limits from the constants. |
| 38 | 2026-11-12 | Tests (R-50) | The AI's first hosted-mode test setup dropped each test's temporary database path, so the app fell back to the real `instance/codecompass.sqlite`, and the demo test overwrote the author's practice data with the demo history. | The AI, from the file's changed time during the run | The author restored the file from OneDrive's version history. Tests now refuse to open anything in `instance/` (`tests/test_isolation.py`). |
| 39 | 2026-11-12 | Backup (R-46, R-55) | Restoring a backup kept `javascript:` links, which would run when clicked. | Security review | Only web links become links. |
| 40 | 2026-11-12 | Hosted mode (R-52) | Restoring into an account could take ids PostgreSQL had not handed out yet, blocking other accounts from adding problems. | Security review | Only ids already handed out are kept. |
| 41 | 2026-11-12 | Sign-in (R-51) | The return-to page after sign-in accepted `/\example.com`, another site. | Security review | Backslashes and control characters refused. |
| 42 | 2026-11-12 | Hosted mode (R-53) | Form tokens were compared as text, so a non-ASCII token caused a server error. | Security review | Compared as bytes. |
| 43 | 2026-11-12 | Sign-in (R-51) | Signing in always went to the dashboard, because the session was cleared before the page asked for was read. | Fourth review | `6ff82d4` |
| 44 | 2026-11-12 | Demo (R-25) | Loading the demo into a hosted account deleted the account's custom problems and pattern goals. | Fourth review | `6ff82d4` |
| 45 | 2026-11-12 | Hosted mode (R-39, R-54) | A running sync ended Undo within a second and kept writing into an account that had just been cleared. | Fourth review | `6ff82d4` |
| 46 | 2026-11-12 | Hosted mode (R-50) | Two instances starting together could both load the catalog, and one failed. | Fourth review | `6ff82d4` |
| 47 | 2026-11-12 | Backup (R-46, R-55) | A hosted backup dropped a custom problem's link once the catalog had the same link. | Fourth review | `6ff82d4` |
| 48 | 2026-11-12 | Lookup (R-35, R-54) | Hosted lookups were not spaced across accounts, as the rule for sync requires. | Fourth review | `6ff82d4` |
| 49 | 2026-11-12 | Backup (R-46, R-53) | The form-token check read a restore's upload under the smaller limit for other uploads. | Fourth review | `6ff82d4` |
| 50 | 2026-11-12 | Code rules | Hosted-only libraries went into the file local installs use, and an account's first day used the server's clock, both against CLAUDE.md. | Fourth review | `6ff82d4` |
| 51 | 2026-11-12 | Hosted mode | A table name in `pg.py` was misspelled. | Fourth review | `6ff82d4` |
| 52 | 2026-11-22 | Pattern guides (R-59) | The feature was committed after only the local tests, since no PostgreSQL server was running; the hosted run then failed a help-page test, whose check that hosted mode never names LeetCode also caught the LeetCode Explore guides. | Hosted test run | The check covers the page outside the guides (`e4accb6`). |
| 53 | 2026-11-22 | Layout (R-59) | At phone width, a guide's site name split across lines and "Trick" sat alone on a line. | Browser check | Each detail kept whole (`e4accb6`). |
| 54 | 2026-11-22 | Layout | The first UI review pass looked at History only on a wide screen, so its list's sideways scroll on phones was found a pass later than the same problem on Reviews and pattern pages. | AI's second browser pass | `a4646d2` |
| 55 | 2026-11-22 | Prep plan (R-44) | A plan page used only its own interview's patterns, though interviews on the same date share one plan. | Fifth review | `6527b98` |
| 56 | 2026-11-22 | Prep plan (R-15, R-44) | The plan was rebuilt from each new today, so its rotation and mixed review day never reached Practice next. The tests built the plan from one day only. | Fifth review | Counted back from the interview (`6527b98`). |
| 57 | 2026-11-22 | Sync (R-33) | Stopping a sync when the data changed covered the background sync but not the one run within the request without the page's script. | Fifth review | `6527b98` |
| 58 | 2026-11-22 | Sync (R-33) | A stopped sync still blocked a new one until its requests returned. | Fifth review | `6527b98` |
| 59 | 2026-11-22 | Prep plan (R-44) | Another interview's advanced patterns could enter a plan. | Fifth review | `6527b98` |
| 60 | 2026-11-23 | Testing | Before the release, the AI reported the suite as passing in both modes after one run with `CODECOMPASS_TEST_PG` set, which runs hosted mode only. | AI's check of the test counts | Local mode run separately, and passed, before the fixes were committed. |
| 61 | 2026-11-25 | Accounts (R-51) | The account tool told accounts apart only by name and way of signing in, though Google names are not unique. | Sixth review | Ids listed, and `--id` added. |
| 62 | 2026-11-27 | Hide details (R-61) | The log form placed the setting on the dashboard. | Sixth review | Names and links settings. |
| 63 | 2026-11-25 | Sign-in (R-51) | Making an account was linked from the sign-in page only when GitHub or Google was set up. | Sixth review | Always linked. |
| 64 | 2026-11-27 | Accounts (R-51) | The first version of finding 1's fix left an id of 0 out of its "no account" message, since 0 is false in Python. | The new test, in hosted mode | Checked against None. |
| 65 | 2026-11-27 | Testing | The new test for finding 1 assumed the hosted test database held only its two accounts, so it failed in hosted mode only; the local run skips it. | Hosted test run | It selects Google accounts. |
| 66 | 2026-11-27 | Review | The AI's question to the author called the range six commits; it is five. | AI's check while recording | Recorded as five. |
| 67 | 2026-11-29 | Accounts (R-51) | The first version of the `last_seen` backfill read `sessions` before `schema_pg_shared.sql` creates that table, so it would fail on a new database. | AI's check before running it | Moved below the table, and run on a copy of older rows. |
| 68 | 2026-11-29 | Editing | An edit script copied one pattern from garbled output, so it wrote `constants.py` and stopped before `auth.py`. | The script's own check | Pattern corrected and rerun. |
| 69 | 2026-11-29 | Accounts (R-51) | Counting accounts for the cap could fail when an account was deleted at the same moment. | Seventh review | Finding 1. |
| 70 | 2026-11-29 | Validation | The cap's environment variable was checked with `str.isdigit()`, repeating item 37. | Seventh review | Finding 7. |
| 71 | 2026-11-29 | Testing | The cap tests set the cap in a way the new environment variable overrides. | Seventh review | Finding 8. |
| 72 | 2026-11-07 to 12 | Validation, lookup, hosted sync | Three bugs from earlier commits: `str.isdigit()` left in 8 places after item 37 (`4f0aee9`, `4f102b4`), lookup errors from damaged replies (`6fb83cd`), and a running hosted sync step storing into a cleared account after item 45 (`1abe70f`). Two of them are fixes made in one place and not carried to similar code, as in items 15 and 57. | Seventh review | Findings 2 to 4. |
| 73 | 2026-11-11 to 12 | Hosted mode (R-33, R-52) | Matching sync items to problems by link (`bf2b1f1`) assumed one problem per link, which hosted mode's shared and owned rows broke (`1abe70f`). | Seventh review | Finding 5. |
| 74 | 2026-11-29 | Review | For finding 6, the AI offered the author "a correct password always passes", which would let anyone over the limit keep guessing until a guess was right. The author chose it. | AI's check before writing it | The AI explained the flaw, and the author chose trusted browsers. |
| 75 | 2026-11-29 | Testing | The first test for finding 4 cleared the account during a site's first request, so the sync stopped before storing and the test passed without the fix. | AI's run of the test without the fix | It clears the account as a site's last request returns. |
| 76 | 2026-11-29 | Testing | The test for finding 5 failed without the fix only because a database trigger refused its setup, and the AI reported it as failing correctly; with the fix, the hosted run then failed the same way. | Hosted test run | The setup marks itself as a catalog load, as `catalog.load` does; without the fix it now fails on the duplicate. |
| 77 | 2026-11-29 | Testing | A test for finding 6 took a redirect as a successful sign-in, but a refused sign-in redirects too. | The test failing | Checks the stored password instead. |
| 78 | 2026-11-29 | Hosted mode (R-13, R-19, R-28) | The seventh review's fix for problems sharing a link covered lookups by link but not recommendations, sibling choice, or CSV import, repeating item 73. | Eighth review | Findings 2 and 3. |
| 79 | 2026-11-12 to 29 | Hosted sync, lookup, sign-in (R-33, R-35, R-42, R-51, R-54) | Bugs from earlier commits: a username changed mid-sync, a late step writing the job back, compressed Codeforces errors, an AtCoder lookup waiting too long, the raw reply to a signed-out form, and "not now" on a stale review queue. | Eighth review | Findings 1, 4 to 7, and 10. |
| 80 | 2026-11-29 | Code rules | Three tunable values were still outside `core/constants.py` after the seventh review moved two others for the same rule. | Eighth review | Finding 9. |
| 81 | 2026-11-12 to 25 | Sign-in (R-51) | Google's ID token was accepted without naming this site as its audience, and names from GitHub and Google were stored with control characters. | Security review of the new sign-in methods | Both fixed. |
| 82 | 2026-12-02 | Hosted sync (R-54) | The first version of finding 5's fix read the job again at the end of a step, and returned nothing when the account's data had been deleted during the step, so the sync request failed with a server error. | Hosted test run | Falls back to the job it ran. |
| 83 | 2026-12-02 | Editing | An edit script rewrote `picker.py` with different line endings, and another wrote the control characters for a new test into the file itself instead of their escapes, so the test file did not load. | AI's check, and the test run | Line endings restored, and the escapes written out. |
| 84 | 2026-12-02 | Testing | The new test for names with control characters assumed the hosted test database held only its two accounts, repeating item 65. | Hosted test run | It checks only its own accounts. |
| 85 | 2026-12-07 | Quant (R-44, R-62) | The quant change split recommendations, levels, and the interview's patterns by kind, but not the interview's prep plan, which still drew from both kinds. | Ninth review | Finding 1. |
| 86 | 2026-12-07 | Problem links (R-38) | The link rules for the new quant sites were not run against the entries added with them: one Coldwell page with a title after its number and four OpenQuant names with an apostrophe did not fit, and Coldwell names were compared case-sensitively. | Ninth review | Findings 2, 3, and 6. |
| 87 | 2026-12-07 | Quant (R-62) | The new quant list was added to the "Not now" forms' refresh but not to the undo form's, repeating item 15. | Ninth review | Finding 5. |
| 88 | 2026-12-07 | Dashboard | The scrolling columns were checked in the browser only after scrolling the page down to the board, so the out-of-reach bottom seen from the top of the page was missed. | Ninth review | Finding 4. |
| 89 | 2026-12-07 | Catalog (R-01, R-37) | Project Euler tags drawn automatically picked up noisy words: "triangle" in triangle numbers, and in the solutions C++'s `vector`, Nim's heaps, a grid called a matrix, and each linked term counted twice through its address. | AI's sample check | Corrected in the drafting scripts, which are not in the repo, before the data was committed (`3d6428c`). |
| 90 | 2026-12-07 | Review fix | The first version of finding 2's fix tested a link against `coldwell_link("")`, which ends in `.htm`, so no Coldwell link would ever have matched. | AI's check of the fix | Tests the site's address instead. |
| 91 | 2026-12-07 | Backups (R-46, R-55) | The catalog version added to `schema.sql` went into every backup with a new random value, and deleting the row still left its bytes in the file, so two backups of the same data differed. | Hosted test run | Backups leave the version out, with SQLite's secure delete; fixed before `d914abd` was committed. |
| 92 | 2026-12-07 | Hosted pool | The pool's size of 5 was chosen without counting the sync steps that hold a connection for seconds. | Tenth review, and the security review alongside | Finding 1. |
| 93 | 2026-12-07 | Catalog kept in memory | Splitting one read of the problems into two made them inconsistent while the catalog loads, which the single read had never been. | Tenth review | Finding 2. |
| 94 | 2026-12-07 | Hosted pool | The pool kept connections across a fork, which the per-request connections before it never had to consider. | Tenth review | Finding 3. |
| 95 | 2026-12-07 | Editing | A commit message was written without the blank line after its subject, so the whole first paragraph became the subject. | AI's check | Rewritten before it was pushed. |

Most mistakes were caught by a test, a browser check, or a code review before the feature was used. Items 10 and 11 were design choices the author corrected, and item 15 shows a fix made in one place and not carried to similar code. In the second review, items 26 and 28 repeat that pattern: limits and rules that existed in one place (AtCoder's paging guard, `core/` for rules) were not carried to new code, and items 20 to 23 show that most layout mistakes were caught only by looking at the page. In the third review, items 32 and 35 are mistakes introduced by the second review's own fixes, which argues for reviewing each fix with the same care as new work. Item 38 is the most serious so far: test code reached real data, which a guard now prevents. Items 39 to 42 came from the security review of hosted mode, in `security_review.md`; three of them concern files or input from someone else, which the single-user design had never had to expect. In the fourth review, nine of the ten findings are in hosted mode, which the security review had checked against attackers but not for ordinary use across accounts, instances, and serverless steps: items 45, 46, and 48 each follow from many requests sharing one database and one address, which local mode never meets. Item 52 shows a change that touched hosted mode committed after only the local tests. In the fifth review, item 57 repeats the pattern of item 15: a fix made for one way into the code (the background sync) was not carried to the other, and item 56 shows a rule tested only on the day it was first seen, which a check of the same plan from a later day would have caught. In the seventh review, item 72 repeats the same pattern twice more (items 37 and 45 were each fixed in one place only), and items 75 and 76 show that a test checked only with its fix can pass, or fail, for the wrong reason: running each new test without its fix caught one, and the hosted run caught the other. In the ninth review, items 85 and 87 repeat item 15's pattern twice more: the quant change carried its split by kind to most places that needed it but not to the prep plan, and gave the new list to the "Not now" forms but not to Undo. Item 86 shows link rules written without being run against the data added with them, which one loop over the catalog would have caught. In the tenth review, items 92 to 94 come from one change, connections shared across requests and processes, each a case that one connection per request had made impossible: a slow request crowding out others, a read split in two, and a fork. Item 91 was caught by a test of backups written for another reason, which argues for running both modes before each commit, as was done.

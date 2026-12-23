# CodeCompass

[![Tests](https://github.com/mattblferrer/code-compass/actions/workflows/tests.yml/badge.svg)](https://github.com/mattblferrer/code-compass/actions/workflows/tests.yml)

CodeCompass tracks your coding-interview practice by pattern, such as two pointers, sliding window, or graph traversal. It shows how well you know each pattern, reminds you to review problems before you forget them, and suggests up to five problems to do next, each with the reason it was picked.

**[Open the website](https://codecompass-practice.vercel.app/)** (needs an account) or [try it on your computer with sample data](#try-it-with-sample-data).

![CodeCompass dashboard with the next problem to do, more suggestions, the weakest patterns, and eight weeks of practice](.github/images/dashboard.png)

*The dashboard, with the demo's made-up practice history.*

## Highlights

- **Almost 4,000 problems:** coding problems from LeetCode, Codeforces, CSES, AtCoder, HackerRank, and Project Euler, plus optional quant and security sets that you turn on in Settings.
- **Scores that count help:** you log each problem as solved alone, solved with hints, solved after viewing the solution, or not solved, and the score reflects that.
- **Easy to bring your history:** import a spreadsheet, or sync your submissions from Codeforces, AtCoder, LeetCode, or CryptoHack by username (LeetCode only on your own computer).
- **Two ways to run it:** on your own computer, where it works offline and keeps your data in one file, or as a website where each person signs in to their own account.
- **570+ tests**, run on SQLite and PostgreSQL on every push.

The scoring, review, and recommendation rules are written up in [docs/rules.md](docs/rules.md).

## How I built this

I spoke with three people preparing for technical interviews, then set the requirements and decided the scoring, review, and recommendation rules. I built the app with Claude Code.

## Run it on your computer

You need Python. In PowerShell, in the project folder:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-local.txt
flask --app codecompass run
```

Then open http://127.0.0.1:5000. Your data is saved in `instance/codecompass.sqlite`. Next time, you only need the second and last lines.

To keep a separate copy, for example one per tester, set the `CODECOMPASS_DATABASE` environment variable to another file before starting the app.

### Use it from your phone

Start the app with `flask --app codecompass run --host 0.0.0.0`, then open the laptop's IP address on port 5000 from a phone on the same Wi-Fi. On your computer the app has no sign-in, so do this only on a network you trust.

To keep it on the phone's home screen, add it from the browser's menu (Help, Installing the app, says how). Over Wi-Fi this makes a shortcut; browsers install it as an app with its own window only over HTTPS, as on the website version, or on the computer running it.

### Try it with sample data

The demo fills its own database with 8 weeks of made-up practice on the real catalog, so it never touches your data:

```
$env:CODECOMPASS_DEMO = "1"
flask --app codecompass demo
flask --app codecompass run
```

Run `flask --app codecompass demo` again to move the made-up history up to today. To go back to your own data, run `Remove-Item Env:CODECOMPASS_DEMO` or open a new PowerShell window.

## The website version

The same app can run as a website where people sign in with GitHub, Google, or a username and password, and each account sees only its own data. It runs on Vercel with a Neon PostgreSQL database. [docs/deploying.md](docs/deploying.md) explains how to set it up.

The website and a copy on your computer are separate. To move your data from one to the other, download a backup in Settings on one and restore it on the other.

## For developers

[docs/requirements.md](docs/requirements.md) describes how everything should behave. Requirement IDs such as R-37 below refer to it.

### Install for development

`requirements-local.txt` installs only Flask, which is all the app needs on your computer. `requirements.txt` adds the website's libraries (PostgreSQL, and GitHub and Google sign-in), and is what Vercel installs. The tests need both, so install `requirements-dev.txt`, which adds pytest to them:

```
pip install -r requirements-dev.txt
```

### Run the tests

```
pytest
```

This runs every test against the local version. To test the website version too, start a PostgreSQL server just for tests with Docker (never the live database), and point the tests at it:

```
docker run -d --name codecompass-pg -e POSTGRES_PASSWORD=test -e POSTGRES_INITDB_ARGS=--locale=C.UTF-8 -p 127.0.0.1:54329:5432 postgres:17
$env:CODECOMPASS_TEST_PG = "postgresql://postgres:test@127.0.0.1:54329/postgres"
pytest
```

Each test gets its own database on that server. Tests never open the real data in `instance/`; a test that tries stops with an error.

GitHub Actions runs the tests both ways on every push to `main` and every pull request (`.github/workflows/tests.yml`).

### Refresh the problem reserve

Besides the reviewed catalog, the app keeps a reserve of Codeforces, AtCoder, and Project Euler problems that were not reviewed by hand (R-37). It suggests a reserve problem only when no catalog problem fits. The reserve is `codecompass/data/reserve.csv`, built from:

- a saved copy of the Codeforces problem set
- `codecompass/data/atcoder_reserve_source.csv`, AtCoder problems tagged from their editorials
- `codecompass/data/projecteuler_reserve_source.csv`, Project Euler problems tagged from their statements
- `codecompass/data/reserve_corrections.csv`, if it exists: fixes to Codeforces patterns, drawn from editorials and accepted code (see `docs/rules.md`)

`codecompass/data/reserve_unmapped.csv` lists the problems the reserve cannot hold, so the custom-problem form can still fill in their details. The app never downloads any of these files. To refresh them:

```
curl -o problemset.json https://codeforces.com/api/problemset.problems
flask --app codecompass build-reserve problemset.json
```

### Update the pattern guides

Each pattern's page lists outside guides chosen in `docs/resources.md` (R-59). After editing that file, rebuild the data file the app reads, then check for broken links:

```
flask --app codecompass build-resources
python scripts/check_resource_links.py
```

The check script is the only code that visits the guides. The app never fetches them, and the tests never run the script.

### Where things are

- `codecompass/core/`: scoring, scheduling, and recommendation logic as plain functions, with no Flask imports
- `codecompass/state.py`: reads the database and runs the rules for the dashboard
- `codecompass/views.py`: routes
- `codecompass/queries.py`: the database reads and writes the routes share
- `codecompass/sync.py` and `codecompass/remote.py`: syncing, and the only code that contacts practice sites
- `codecompass/db.py` and `codecompass/schema.sql`: SQLite connection and tables
- `codecompass/pg.py`, `schema_pg_shared.sql`, and `schema_pg_user.sql`: the website's PostgreSQL connection, shared tables, and per-account tables
- `codecompass/auth.py` and `codecompass/limits.py`: the website's sign-in (GitHub, Google, and username and password), form tokens, and limits
- `codecompass/transfer.py`: an account's data as a backup file, and back
- `api/index.py` and `vercel.json`: the website's entry point on Vercel
- `codecompass/catalog.py` and `codecompass/data/`: the pattern list, catalog, and reserve, loaded at each start when they change
- `codecompass/picker.py`: finding a problem to log by title, or by site and ID
- `codecompass/demo.py`: the demo data
- `codecompass/templates/`: Jinja templates
- `codecompass/static/css/app.css`: the stylesheet, using system fonts so the app works offline
- `codecompass/static_files.py`: a version in each static file's address, so browsers keep it until it changes
- `codecompass/pwa.py`, `static/js/service_worker.js`, and `static/icons/`: installing the app on a phone or computer (R-63). After changing the mark in `static/favicon.svg`, redraw the icons with `python scripts/make_app_icons.py`

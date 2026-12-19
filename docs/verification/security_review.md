# Security review of hosted mode (R-53)

R-53 asks for a security review before anyone other than the author signs in to the hosted site. This is that review.

- **Date:** 2026-11-12
- **Scope:** hosted mode as committed in `1abe70f` (R-50 to R-56): sign-in and sessions (`auth.py`), the per-account split in PostgreSQL (`pg.py`, `schema_pg_shared.sql`, `schema_pg_user.sql`), backups between modes (`transfer.py`, `backup.py`), the stepped sync (`sync.py`, `remote.py`), limits (`limits.py`), the templates and scripts, and the Vercel and Neon setup (`api/index.py`, `vercel.json`, `docs/deploying.md`). Local mode was checked wherever it shares code with these.
- **Method:** the AI read the code for each area below, looking at what an outsider, a signed-in account, or a crafted file could reach. Each suspected problem was confirmed before it was counted: on the real libraries (`hmac.compare_digest`, a PostgreSQL 17 identity column, Werkzeug's redirect), or by following the code from input to page. The author chose which findings to fix. The content policy was then checked in Chrome on the dashboard, Progress, History, Settings, Log, and a pattern page, with no violations in the console.
- **Not covered:** the live deployment (Vercel's and Neon's own settings, GitHub's sign-in pages), which needs checking once deployed; load and denial of service beyond the limits below; and third-party library code.
- **Tests:** 475 passing in local mode (33 hosted-only skipped) and 498 in hosted mode (10 local-only skipped). `tests/test_security.py` covers each finding.

## Findings

| # | Severity | Finding | Fix |
| --- | --- | --- | --- |
| 1 | High | A restored backup kept problem links, solution links, and sync item links as written, including `javascript:` links. Restoring a file someone handed over, then clicking "Open problem", would run their script in the signed-in session, able to read or delete the account's data. Local mode had the same gap. Forms and CSV import already refused such links. | Only web links (http or https) become links on any page, whatever their source (the `web_link` filter); restoring into an account also drops other links. |
| 2 | Medium | Restoring a backup reused a custom problem's id when it was free. PostgreSQL's identity counter does not move past ids inserted by hand, so a crafted backup could take the ids it would hand out next, and every other account's new custom or synced problem would fail until the counter passed them. | An id is kept only if PostgreSQL has already handed it out (as for Undo), so it can never be handed out again. |
| 3 | Medium | The page to return to after signing in accepted `/\evil.example`, which browsers read as another site, so a link to `/signin?next=/\evil.example` sent people there right after signing in. The hint button's redirect had the same gap, behind a form token. | One check, `local_path`, refuses a backslash, a control character, or `//`, for both. |
| 4 | Low | A form token with non-ASCII characters made `hmac.compare_digest` raise an error, so the request failed with a server error instead of being refused. Nothing changed. | Tokens are compared as bytes. |

## Hardening added

| Area | Before | Now |
| --- | --- | --- |
| Content-Security-Policy | None | Only this site's scripts run; forms post only here or to GitHub; no framing, plugins, or base URL. The one script that sat in the page (applying the saved theme) is now a file. Styles in attributes are still allowed, since charts and score tiles use them. |
| Caching | Pages carried no cache rule | `Cache-Control: no-store` on every page except static files, so no browser or shared cache keeps an account's data. |
| Reading uploaded backups | Opened as a trusted database | SQLite's defensive mode and untrusted-schema setting, as SQLite advises for files from elsewhere; a file with triggers or views is refused, since CodeCompass's database has none and they could run their own SQL after a restore. |
| Database connection | `sslmode=require` encrypts without checking Neon's certificate | `docs/deploying.md` uses `sslmode=verify-full`; the app then checks the certificate against certifi's authorities. |
| Accounts | No way to see or remove accounts, so throwaway GitHub accounts could fill the 50-account cap | `flask --app codecompass accounts` lists them, and `accounts delete <username>` removes one, from the author's laptop. The site has no admin page. |

## Checks that passed

| Area | What was checked | Result |
| --- | --- | --- |
| SQL injection | Every query in the changed code | Pass. Values are always parameters, quoted by psycopg; table and schema names come from constants or the integer account id. |
| Sessions | `auth.py` | Pass. The browser holds a random token; the database keeps only its SHA-256 hash. Signing out deletes it, so a copied cookie stops working; sessions end after 30 days unused; signing in clears the old session, so one cannot be planted. Cookies are Secure, HttpOnly, and SameSite=Lax. |
| GitHub sign-in | Authlib's flow | Pass. Authlib checks the state value, so another site cannot finish a sign-in for someone; only the public profile is asked for; no password is stored anywhere (a test checks the columns). |
| Secrets | Configuration | Pass. Every secret comes from environment variables; hosted mode will not start without a fixed secret key; none is in the repository. |
| Keeping accounts apart (R-52) | `pg.py`, the schemas, every route taking an id | Pass. Each request's connection reaches only its account's schema; the `problems` view shows only shared and own custom problems; a trigger refuses changes to shared problems outside the catalog load; routes look problems up through the view and return 404 for another account's. Tests try every kind of id from a second account. |
| Forged form posts | Every POST route and script | Pass after finding 4. Every form carries the session's token and every script sends it; posts without it are refused. |
| Outgoing requests (R-03) | `remote.py`, `auth.py` | Pass. Requests go only to the documented hosts; redirects to another host are refused; GitHub is contacted only while signing in. |
| HTTPS and headers | `auth.py` | Pass. Plain HTTP redirects to HTTPS; HSTS, nosniff, DENY framing, and same-origin referrers are set. The original scheme and address come from Vercel's forwarded headers, which Vercel sets itself. |
| Limits | `limits.py` and the routes | Pass. Sign-ins per address, and uploads and sync starts per account, are limited; one sync per account at a time; requests to each site are spaced across all accounts. |
| Errors | Error responses | Pass. Hosted mode never runs in debug mode, so errors show a plain page without details. |
| Page output | Templates | Pass after finding 1. Jinja escapes everything; the two places that build HTML in Python escape their values; JSON in attributes is escaped by `tojson`. |

## Later changes

- **2026-11-29, password tries per username (R-53).** The limit on password tries per username, from any address, let anyone who knew a username keep its owner from signing in, and from changing the password, by sending wrong guesses. The sixth code review found it, and the author first kept it as a trade-off; after the seventh review, the author chose to trust the owner's browsers instead (OWASP's "device cookie" approach). A browser that signs in to a username account with its password gets a cookie, signed with the site's secret key, naming the account and holding a fingerprint (an HMAC under the secret key) of the password's stored hash. For 30 days after its latest sign-in, that browser skips the per-username limit, though not the per-address one. A new password, changed or reset, changes the fingerprint, so every browser's trust ends; a cookie that is forged, too old, or for another password is ignored. The cookie holds no password and nothing that helps guess one, and is Secure, HttpOnly, and SameSite=Lax like the session cookie. Tries of the current password on the account page are now counted per account, apart from sign-in's count, so others' guesses never block a signed-in owner. Tests in `tests/test_hosted.py` cover each case.

## Review of the new sign-in methods

- **Date:** 2026-12-01, with the fixes on 2026-12-02
- **Scope:** Google sign-in and username-and-password accounts (R-51), added in `c26a920` after the review above, with the changes since: the trusted browsers (R-53), the account cap set at start, and the account tool. That is `auth.py`, `limits.py`, the users table in `schema_pg_shared.sql`, the sign-in, sign-up, and account templates, the privacy notice, and their tests. The live site's settings are still not covered.
- **Method:** the AI read the code for each area below, from what an outsider, a signed-in account, or a reply from Google could reach. Authlib's checks were read in the installed version (1.9.5) and tried with made-up ID tokens. The author chose to fix both findings. The code review that ran alongside is the eighth in `code_review.md`.
- **Tests:** `tests/test_hosted.py` covers both findings, and each new test failed without its fix.

### Findings

| # | Severity | Finding | Fix |
| --- | --- | --- | --- |
| 1 | Low | Authlib checks an ID token's audience only when told to. It required the token to name this site as its authorized party only when the audience named another, so a token for another site that also named this one would pass. The token comes straight from Google's token endpoint over HTTPS, in exchange for a code and this site's secret, so it cannot be swapped in practice. | The token must name this site's client ID as its audience, and its issuer must be Google (`auth.google_claims`). |
| 2 | Low | Names from Google, and display names from GitHub, were stored with control and format characters, and the account tool printed them to the author's terminal, where codes such as `ESC [2J` act. Pages were safe: Jinja escapes them. | Control and format characters are dropped when a name is stored (`auth.printable`). |

### Checks that passed

| Area | What was checked | Result |
| --- | --- | --- |
| Google sign-in | Authlib's flow and the claims it checks | Pass after finding 1. Authlib checks the state value and the nonce, the token's signature against Google's published keys, its issuer, expiry, and issue time. Only `openid profile` is asked for, so no email is stored. A reply without a usable ID is refused. |
| Password storage | `make_password_account`, `set_password` | Pass. Werkzeug's salted scrypt hash, never the password; at most 256 characters, so hashing stays cheap. |
| Telling usernames apart | `check_password`, the sign-in messages | Pass. A wrong password and an unknown username get the same message and take as long, since an unknown username is checked against a stand-in hash. |
| Usernames | `validate_new_login`, the users table | Pass. ASCII letters, digits, dots, dashes, and underscores only, so Python and PostgreSQL agree on case. A unique index on the lower-case username, and the sign-up lock, keep two accounts from taking one name at once. |
| Password guessing | `limits.py`, the trusted-browser cookie | Pass. Sign-ins are limited per address, and password tries per username from any address; a trusted browser skips only the second. The cookie is signed with the secret key and holds a fingerprint of the stored hash, so it cannot be forged and a new password ends it. Tries of the current password on the account page are limited per account. |
| Sessions | `start_session`, `set_password`, the reset command | Pass. Signing in clears the old session and its form token; a password change ends every other session, and a reset ends them all. A reset password has 16 random characters. |
| Forged form posts | Sign-in, sign-up, password change, account deletion | Pass. Each is a POST with the session's form token; the GitHub and Google buttons are posts too, so another site cannot start a sign-in. |
| Return page | `_safe_next` | Pass. Only a path on this site, after sign-in, sign-up, or the new return after a session ends mid-form. |
| Page output | The sign-in, password, and account templates | Pass. Names and usernames are escaped by Jinja. |

## Review of the installable app and the database changes

- **Date:** 2026-12-07
- **Scope:** the commits from `a684990` to `5296286`, which the tenth code review in `code_review.md` also covers. That is the installable app (R-63), whose manifest, service worker, and offline page open without signing in; the ignored local files; the catalog and reserve kept in memory, which every account's requests now share, with the catalog's version and the trigger that changes it; hosted mode's connection pool, whose connections pass from one account's request to another's; and the backups' change.
- **Method:** the AI read the changes, looking at what an outsider, a signed-in account, or one account's request left behind for the next could reach. Each suspected problem was confirmed in the code or on the installed libraries (`psycopg_pool` 3.3.3's handling of returned connections and its log messages). The author chose to fix both findings, which the code review found as well (its findings 1 and 3).
- **Not covered:** the live deployment, as before.
- **Tests:** 660 passing in local mode and 724 in hosted mode after the fixes. Two hosted tests cover the pool: a connection one account returns serves the next with its own search path, and a connection the server closed is replaced.

### Findings

| # | Severity | Finding | Fix |
| --- | --- | --- | --- |
| 1 | Low | Availability: each hosted process held at most 5 connections, and a sync step keeps one for up to 8 seconds, so a few accounts syncing at once could hold up everyone else's pages in that process for 15 seconds, then fail them. | The pool holds up to 20 (code review finding 1). |
| 2 | Low | Under a server that forks its workers after loading the app, which the live site does not use, the workers would have shared the connection kept from the start, so two accounts' queries could have run on one connection (R-52). | Every pool is closed before a fork (code review finding 3). |

### Checks that passed

| Area | What was checked | Result |
| --- | --- | --- |
| Pages open without signing in | The manifest, the service worker, and the offline page | Pass. None reads the database or shows an account; the offline page links only to the dashboard, which asks for sign-in as before. |
| Service worker | What it caches and which requests it answers | Pass. It keeps only the app's own static files and the offline page, never a page with someone's data, which is still sent "no-store". It handles only GET requests to the site itself, and serves pages from the network, falling back to the offline page. The content policy allows it (`default-src 'self'`). |
| Shared catalog in memory | `_shared_problems`, `_shared_where` | Pass. It holds only shared rows (no owner), read with the same filter for every account; each account's custom problems are read on every request through its own view. A new catalog version can come only from loading the catalog, since shared rows change only with `codecompass.catalog` on. |
| Shared problem dicts | Every use of the problems a request reads | Pass. Nothing changes them, so nothing one request adds can show in another's. A test checks that the kept copy is unchanged after requests. |
| Pooled connections between accounts | `pg.Connection`, `close` | Pass. Every borrowed connection has its search path set before its first query, outside any transaction so no rollback undoes it. A connection is rolled back before it is returned. Nothing else is set for a session: other settings are `SET LOCAL`, the code makes no temporary tables, and the client-side cursors prepare no statements. The catalog's advisory lock is released in a `finally`. |
| Pool logs | `psycopg_pool` 3.3.3's warnings | Pass. They name the host, user, and database, never the password. |
| Backups | `export_account` | Pass. The catalog version is left out and its bytes zeroed, so a backup holds only the account's data. |
| Ignored files | `.gitignore` | Pass. Environment files, local Claude Code settings, and databases are ignored; no tracked file is affected. |

## Review of local mode

- **Date:** 2026-12-19
- **Scope:** local mode, which has no sign-in and assumes a single trusted user on their own machine (section 2). This is outside R-53, which covers hosted mode; it was done as part of the final review alongside the dashboard changes.
- **Method:** the AI read the request handling and sent cross-site and foreign-host requests to a local copy with a test client.
- **Tests:** `tests/test_security.py::test_local_mode_refuses_cross_site_and_foreign_host` (local mode only), which failed before the fix.

### Findings

| # | Severity | Finding | Fix |
| --- | --- | --- | --- |
| 1 | Medium | Local mode has no sign-in, so merely reaching the app stands in for the user. It accepted state-changing form posts made from other sites, and served requests under any host name, so a web page open in the same browser could erase the data, or read it by rebinding its own name to a local address. Hosted mode was already protected (form tokens, forwarded-host handling). | A local-mode request guard refuses a post that is not same-origin (by `Sec-Fetch-Site`, then `Origin`), and any request whose Host is not localhost, a `.localhost` name, or an IP address; `CODECOMPASS_ALLOWED_HOSTS` adds more. A client the user runs themselves, which sends neither header, is unaffected. |

This is defense in depth for a mode that assumes a trusted machine (section 2); it is not a substitute for the hosted-mode protections, and local mode still has one user and no account separation.

## Accepted risks

- **A very long first sync** (a username with tens of thousands of submissions) holds a site's turns for minutes, and other accounts' syncs wait. Acceptable at 50 accounts; the per-account sync start limit bounds it.
- **Usage limits.** Anyone signed in can make requests until Vercel's or Neon's free-plan limits are reached; there is no per-account request limit beyond those above. Vercel's own firewall can be turned on if that happens.
- **CSV export** writes titles as stored; a spreadsheet may treat a title starting with `=` as a formula. Titles come from the user or from the problem sites, not from other accounts.
- **Signing out** ends only that browser's session; there is no "sign out everywhere". Deleting the account ends them all; changing the password ends every other one.
- **Making an account says whether a username is taken.** That is needed to pick one; making accounts is limited per address, as signing in is.

These are the author's to revisit if the site grows past testing.

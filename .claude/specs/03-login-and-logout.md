# Spec: Login and Logout

## Overview
Turn the existing `GET /login` page into a working sign-in flow and replace the `/logout` stub. A visitor submits email and password; the app verifies them against the stored werkzeug hash, stores the user id in the Flask session, and redirects to the profile page. Logout clears the session and returns to the landing page. This builds on registration (Step 2), which deliberately did not start a session, and is required before any logged-in page (profile, expenses) can be protected.

## Depends on
- Step 1 — Database setup (`get_db()`, `users` table).
- Step 2 — Registration (`create_user()`, `get_user_by_email()`, redirect to `login`).

## Routes
- `GET /login` — render the sign-in form (exists); if already logged in, redirect to `profile` — public
- `POST /login` — validate input, verify credentials, set `session["user_id"]`, redirect to `profile`; on failure re-render the form with an `error` and HTTP 400 (401 is also acceptable if used consistently) — public
- `GET /logout` — clear the session and redirect to `landing` — logged-in (a logged-out visitor is simply redirected to `landing`, no error)

The existing `login` view is extended to `methods=["GET", "POST"]`. `/profile` and `/expenses/*` stay as stubs; do not implement them. Login redirects to `url_for("profile")` even though that page is still a stub.

## Database changes
No database changes. The existing `users` table has everything needed.

Reuse `get_user_by_email(email)` from `database/db.py`. If a lookup by id is needed for the navbar (e.g. showing the user's name), add `get_user_by_id(user_id)` to `database/db.py` using a parameterised query. No SQL in routes.

## Templates
- **Create:** none
- **Modify:**
  - `templates/login.html` — replace hardcoded `action="/login"` with `action="{{ url_for('login') }}"`; re-populate the `email` input after a failed submit (never the password); keep the existing `{% if error %}` block.
  - `templates/base.html` — navbar is session-aware: when logged in, show a "Sign out" link (`url_for('logout')`) instead of "Sign in" / "Get started". Use a context value (e.g. `g.user` or a context processor) rather than reading the DB in the template.

## Files to change
- `app.py` — set `app.secret_key`; extend `login` to handle POST; implement `logout`; add a way to expose the current user to templates; import `session`, `abort` if needed, and `check_password_hash`.
- `database/db.py` — add `get_user_by_id()` only if needed.
- `templates/login.html` — form action via `url_for`, email re-population.
- `templates/base.html` — session-aware navbar links.
- `CLAUDE.md` — update the routes table (`/login` POST implemented, `/logout` implemented).

## Files to create
- `tests/test_login_logout.py` — pytest tests for the behaviours in the Definition of done. Use a temporary database (monkeypatch `database.db.DB_PATH` to a tmp path), never `expense_tracker.db`.

## New dependencies
No new dependencies. (`check_password_hash` is part of werkzeug, already installed with Flask.)

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug — verify with `check_password_hash`; never log or echo the plain password
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- DB logic lives in `database/db.py` only — routes fetch/validate, call helpers, render or redirect
- Use `url_for()` for every internal link and redirect — never hardcode URLs
- Do not implement other stub routes (`/profile`, `/expenses/*`)
- Secret key: read from an environment variable (e.g. `SECRET_KEY`) with a clearly-dev-only fallback; do not hardcode a production secret
- Email is trimmed and lowercased before lookup, consistent with registration
- Use one generic error message ("Invalid email or password.") for both unknown email and wrong password — do not reveal which was wrong
- Failed login re-renders `login.html` with an `error` and an error status code, not a bare string
- Store only `user_id` in the session; call `session.clear()` on logout and before setting the id on login (avoids session fixation)
- Logout must not error when no one is logged in
- Any new page-specific styles go in a separate `.css` file, not inline `<style>`

## Definition of done
- [ ] `GET /login` renders the form with status 200 when logged out
- [ ] Logging in as the seeded demo user (`demo@spendly.com` / `demo123`) redirects (302) to `/profile` and sets a session cookie
- [ ] Email matching is case-insensitive and ignores surrounding whitespace (`  Demo@Spendly.com ` works)
- [ ] A wrong password shows "Invalid email or password." with a non-2xx status and does not log the user in
- [ ] An unknown email shows the exact same error message as a wrong password
- [ ] After a failed login the email field keeps its value and the password field is empty
- [ ] Visiting `/login` while logged in redirects to `/profile`
- [ ] `GET /logout` while logged in clears the session and redirects (302) to `/`; a subsequent `/login` page shows the form rather than redirecting
- [ ] `GET /logout` while logged out redirects to `/` without error
- [ ] The navbar shows "Sign out" when logged in and "Sign in" / "Get started" when logged out
- [ ] A user registered via `/register` can then log in with the same credentials
- [ ] `pytest tests/test_login_logout.py` passes using a temporary database

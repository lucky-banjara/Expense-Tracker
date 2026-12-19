# CLAUDE.md

## Project overview

Spendly is a lightweight personal expense tracker built with Flask and SQLite.

---

## Architecture
```
spendly/
├── app.py              # All routes — single file, no blueprints
├── database/
│   └── db.py           # SQLite helpers: get_db(), init_db(), seed_db()
├── templates/
│   ├── base.html       # Shared layout — all templates must extend this
│   └── *.html          # One template per page
├── static/
│   ├── css/
│   │   ├── style.css       # Global styles
│   │   ├── landing.css     # Landing-page-only styles
│   │   ├── profile.css     # Profile-page-only styles
│   │   ├── add_expense.css    # Expense form page styles
│   │   └── delete_expense.css # Delete-confirmation-page-only styles
│   └── js/
│       └── main.js         # Vanilla JS only
└── requirements.txt
```

**Where things belong:**
- New routes → `app.py` only, no blueprints
- DB logic → `database/db.py` only, never inline in routes
- New pages → new `.html` file extending `base.html`
- Page-specific styles → new `.css` file, not inline `<style>` tags

---

## Code style

- Python: PEP 8, snake_case for all variables and functions
- Templates: Jinja2 with `url_for()` for every internal link — never hardcode URLs
- Route functions: one responsibility only — fetch data, render template, done
- DB queries: always use parameterized queries (`?` placeholders) — never f-strings in SQL
- Error handling: use `abort()` for HTTP errors, not bare `return "error string"`

---

## Tech constraints

- **Flask only** — no FastAPI, no Django, no other web frameworks
- **SQLite only** — no PostgreSQL, no SQLAlchemy ORM, no external DB
- **Vanilla JS only** — no React, no jQuery, no npm packages
- **No new pip packages** — work within `requirements.txt` as-is unless explicitly told otherwise
- Python 3.10+ assumed — f-strings and `match` statements are fine

---

## Subagent Policy
- Always use a builtin explore subagent for codebase exploration 
  before implementing any new feature
- Always use a subagent to verify test results 
  after any implementation
- When asked to plan, delegate codebase research 
  to a subagent before presenting the plan
- always use a builtin plan subagent in plan mode

---

## Commands
```bash
# Setup
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Run dev server (port 5001)
python app.py

# Run all tests
pytest

# Run a specific test file
pytest tests/test_foo.py

# Run a specific test by name
pytest -k "test_name"

# Run tests with output visible
pytest -s
```

---

## Implemented vs stub routes

| Route | Status |
|---|---|
| `GET /` | Implemented — renders `landing.html` |
| `GET /register` | Implemented — renders `register.html` |
| `POST /register` | Implemented — validates, creates user, redirects to login |
| `GET /login` | Implemented — renders `login.html` |
| `POST /login` | Implemented — verifies credentials, starts session, redirects to profile |
| `GET /logout` | Implemented — clears session, redirects to landing |
| `GET /profile` | Implemented — login required; renders `profile.html` with the user's real data from `database/db.py` (Step 5); optional `start_date` / `end_date` query parameters filter stats, transactions and breakdown (with This month / Last 3 months / Last 6 months shortcuts), invalid values return 400 (Step 6) |
| `GET /expenses/add` | Implemented — login required; renders `add_expense.html` with today's date (Step 7) |
| `POST /expenses/add` | Implemented — login required; validates, saves the expense, redirects to profile (Step 7) |
| `GET /expenses/<id>/edit` | Implemented — login required, owner only (others get 404); renders `edit_expense.html` with the stored values (Step 8) |
| `POST /expenses/<id>/edit` | Implemented — login required, owner only; validates, updates the expense, redirects to profile (Step 8) |
| `GET /expenses/<id>/delete` | Implemented — login required, owner only (others get 404); renders `delete_expense.html` to confirm, deletes nothing (Step 9) |
| `POST /expenses/<id>/delete` | Implemented — login required, owner only; deletes the expense, redirects to profile (Step 9) |

**Do not implement a stub route unless the active task explicitly targets that step.**

---

## Warnings and things to avoid

- **Never use raw string returns for stub routes** once a step is implemented — always render a template
- **Never hardcode URLs** in templates — always use `url_for()`
- **Never put DB logic in route functions** — it belongs in `database/db.py`
- **Never install new packages** mid-feature without flagging it — keep `requirements.txt` in sync
- **Never use JS frameworks** — the frontend is intentionally vanilla
- **`database/db.py` helpers** — check what exists before adding one: `get_user_by_id()` (auth/navbar) and `get_user_profile()` (profile card) are different functions with different return shapes
- **FK enforcement is manual** — SQLite foreign keys are off by default; `get_db()` must run `PRAGMA foreign_keys = ON` on every connection
- The app runs on **port 5001**, not the Flask default 5000 — don't change this
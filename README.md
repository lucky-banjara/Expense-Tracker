# Spendly

A lightweight personal expense tracker built with Flask and SQLite. Amounts are tracked in rupees.

**Live app:** https://spendly-production-8893b8aa.up.railway.app

The live app has no demo account. Register to try it, and don't use a password you use elsewhere.

## Features

- Register, log in and log out
- Add, edit and delete expenses, with a confirmation step before deleting
- Categories: Food, Transport, Bills, Health, Entertainment, Shopping, Other
- Profile page with summary stats, recent transactions and a category breakdown
- Date filtering, with This month, Last 3 months and Last 6 months shortcuts
- Each user can only edit or delete their own expenses

## Tech stack

- Python 3.10+ and Flask
- SQLite, using the standard library `sqlite3` module (no ORM)
- Jinja2 templates, plain CSS and vanilla JavaScript
- pytest for tests
- Hosted on Railway

## Run locally

```bash
git clone https://github.com/lucky-banjara/Expense-Tracker.git
cd Expense-Tracker
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5001.

The database, `expense_tracker.db`, is created on first run. If it has no users, a demo account with sample expenses is added: `demo@spendly.com` / `demo123`.

`python app.py` runs in debug mode and is for local development only.

## Tests

```bash
pytest                      # all tests
pytest tests/test_foo.py    # one file
pytest -k "test_name"       # tests matching a name
```

Tests use temporary databases, so your local data is not touched.

## Project structure

```
app.py              All routes (single file, no blueprints)
database/db.py      SQLite connection, schema, queries and seed data
templates/          Jinja2 templates; pages extend base.html
static/css/         Global and page-specific styles
static/js/main.js   Vanilla JavaScript
tests/              pytest suite
Procfile            Start command used in production
CLAUDE.md           Architecture and coding conventions
.claude/            Claude Code specs, commands and agents
```

## Routes

| Route | Methods | Purpose |
|---|---|---|
| `/` | GET | Landing page |
| `/register` | GET, POST | Create an account |
| `/login` | GET, POST | Sign in |
| `/logout` | GET | Sign out |
| `/terms`, `/privacy` | GET | Terms and privacy pages |
| `/profile` | GET | Dashboard; optional `start_date` and `end_date` filters |
| `/expenses/add` | GET, POST | Add an expense |
| `/expenses/<id>/edit` | GET, POST | Edit your own expense |
| `/expenses/<id>/delete` | GET, POST | Confirm and delete your own expense |

Profile and expense routes require login.

## Configuration

| Variable | Default | In production |
|---|---|---|
| `SECRET_KEY` | An insecure development key | **Required.** A long random value |
| `DATABASE_PATH` | `expense_tracker.db` in the project folder | A file on persistent storage |
| `SEED_DEMO_USER` | Demo account is created | `0`, because the demo password is public |

## Deployment

The app runs on Railway. The `Procfile` starts it with:

```
flask --app app run --host 0.0.0.0 --port $PORT
```

The Railway service has a volume mounted at `/data`, with `DATABASE_PATH=/data/expense_tracker.db`, `SEED_DEMO_USER=0` and a random `SECRET_KEY`.

To deploy an update with the [Railway CLI](https://docs.railway.com/guides/cli), from the project folder:

```bash
railway link    # first time only: choose the spendly project
railway up
```

## Known limitations

- Production uses Flask's built-in server, which suits a demo but not heavy traffic.
- Forms have no CSRF protection.
- Login has no rate limiting.

## Contributing

Follow the conventions in [CLAUDE.md](CLAUDE.md): routes go in `app.py`, database logic in `database/db.py`, queries are parameterized and internal links use `url_for()`.

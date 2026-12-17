# Spec: Add Expense

## Overview
Replace the `GET /expenses/add` stub with a working form so a logged-in user can
record an expense. Until now expenses exist only as seed data, so a newly
registered user sees an empty profile page with no way to fill it. This is the
first write path for the `expenses` table, and Steps 8 and 9 (edit and delete)
build on it.

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`)
- Step 3: Login / Logout (`session["user_id"]`)
- Step 5: Backend routes for the profile page (where new expenses appear)
- Step 6: Date filter on the profile page

## Routes
- `GET /expenses/add` — show the empty form, with the date set to today —
  logged-in
- `POST /expenses/add` — validate, insert the expense, redirect to `profile` —
  logged-in

A logged-out visitor is redirected to `login` for both methods, and nothing is
written. Invalid input re-renders the form with an error message, keeps the
submitted values and returns status 400.

## Database changes
No database changes. The `expenses` table already has `user_id`, `amount`,
`category`, `date` and `description`.

Additions to `database/db.py`:
- `CATEGORIES` — tuple of the fixed list: Food, Transport, Bills, Health,
  Entertainment, Shopping, Other
- `create_expense(user_id, amount, category, expense_date, description)` —
  inserts one row in a transaction and returns the new id

## Templates
- **Create:** `templates/add_expense.html`
  - Form with `method="post"` and action `url_for('add_expense')`
  - `amount`: `type="number"`, `step="0.01"`, `min="0.01"`, required, labelled
    with ₹
  - `category`: `<select>` built from `CATEGORIES`, with an empty placeholder
    option, required
  - `date`: `type="date"`, required
  - `description`: text, optional, `maxlength="200"`
  - "Add expense" submit button and a "Cancel" link to `url_for('profile')`
- **Modify:** `templates/profile.html` — an expense without a description shows
  "—" instead of "None". The "Add expense" button already links to the route.

## Files to change
- `app.py` — implement `add_expense` for GET and POST, with a
  `_validate_expense` helper in the style of `_validate_registration`
- `database/db.py` — add `CATEGORIES` and `create_expense()`
- `templates/profile.html` — empty description fallback
- `CLAUDE.md` — mark `/expenses/add` as implemented in the route table

## Files to create
- `templates/add_expense.html`
- `static/css/add_expense.css` — only what the shared form classes in
  `style.css` do not cover (for example the `<select>`)
- `tests/test_add_expense.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles, no inline `<style>` tags, no JavaScript
- DB logic stays in `database/db.py`
- Use `url_for()` for every internal link and redirect
- Take `user_id` from the session only, never from the form
- Use `_is_logged_in()` for the access check
- Validate on the server, after trimming whitespace; browser attributes are not
  enough:
  - amount is required, a finite number (reject `nan` and `inf`), greater than
    0, at most 10,000,000, with no more than 2 decimal places
  - category is one of `CATEGORIES`
  - date is required and a real date in `YYYY-MM-DD` form (past and future
    dates are both allowed)
  - description is at most 200 characters; an empty one is stored as `NULL`
- Do not implement the edit or delete stubs
- Follow the existing forms: no CSRF tokens in this step
- Tests use a temporary database, never `expense_tracker.db`

## Definition of done
- [ ] "Add expense" on the profile page opens the form, with today's date filled
      in
- [ ] Visiting `/expenses/add` while logged out redirects to `/login`
- [ ] A valid submission redirects to `/profile`, and the total, transaction
      count and category breakdown include the new expense
- [ ] An expense dated today or later appears in the recent transactions list
      (the list shows only the 10 newest by date)
- [ ] An expense with no description is saved and shows "—"
- [ ] A missing, zero, negative, non-numeric or three-decimal amount shows an
      error and saves nothing
- [ ] An unknown category or an invalid date shows an error and saves nothing
- [ ] A description over 200 characters shows an error and saves nothing
- [ ] After an error the form keeps the entered values
- [ ] One user's new expense does not appear on another user's profile
- [ ] The form is usable on a narrow (mobile-width) screen
- [ ] `pytest` passes

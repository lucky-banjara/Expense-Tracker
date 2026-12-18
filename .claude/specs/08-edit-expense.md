# Spec: Edit Expense

## Overview
Replace the `GET /expenses/<id>/edit` stub with a working form so a logged-in
user can correct an expense they recorded. Step 7 made it possible to add
expenses, but a mistake in the amount, category, date or description is still
permanent. This step adds the first update path for the `expenses` table and the
ownership check (a user can only reach their own rows) that Step 9 (delete) will
also need.

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`)
- Step 3: Login / Logout (`session["user_id"]`)
- Step 5: Backend routes for the profile page (the transaction list)
- Step 6: Date filter on the profile page (reaches older expenses)
- Step 7: Add expense (`CATEGORIES`, `_validate_expense()`, the form layout)

## Routes
- `GET /expenses/<int:id>/edit` — show the form filled with the expense's current
  values — logged-in, owner only
- `POST /expenses/<int:id>/edit` — validate, update the expense, redirect to
  `profile` — logged-in, owner only

A logged-out visitor is redirected to `login` for both methods, and nothing is
written. An id that does not exist and an id that belongs to another user both
return 404 (`abort(404)`), so the response does not reveal which ids are taken.
Invalid input re-renders the form with an error message, keeps the submitted
values and returns status 400.

## Database changes
No database changes. The `expenses` table already has every column needed.

Changes to `database/db.py`:
- `get_expense(expense_id, user_id)` — new; returns the row (`id`, `amount`,
  `category`, `date`, `description`) or `None` if no expense has that id and
  owner
- `update_expense(expense_id, user_id, amount, category, expense_date,
  description)` — new; updates one row in a transaction, with both `id` and
  `user_id` in the `WHERE` clause, and returns `True` if a row changed
- `get_recent_transactions()` — also return each expense's `id`, so the profile
  page can link to its edit form

## Templates
- **Create:** `templates/edit_expense.html`
  - Same fields, attributes and layout as `add_expense.html`
  - Form with `method="post"` and action `url_for('edit_expense', id=...)`
  - Fields pre-filled with the stored values: amount with 2 decimal places, the
    current category selected, an empty description shown as an empty input
    (not "None")
  - "Save changes" submit button and a "Cancel" link to `url_for('profile')`
- **Modify:** `templates/profile.html` — add an "Edit" link on every row of the
  transaction table, using `url_for('edit_expense', id=t.id)`. The column header
  must be readable by screen readers, and each link must say which expense it
  edits (for example through `aria-label`).

## Files to change
- `app.py` — implement `edit_expense` for GET and POST; import `abort`,
  `get_expense` and `update_expense`
- `database/db.py` — add `get_expense()` and `update_expense()`; include `id` in
  `get_recent_transactions()`
- `templates/profile.html` — edit link column
- `static/css/profile.css` — styles for the edit link column, if needed
- `tests/test_profile_transactions.py` — the test asserting the exact keys of a
  transaction item must now include `id`
- `CLAUDE.md` — mark `/expenses/<id>/edit` as implemented (GET and POST) in the
  route table

## Files to create
- `templates/edit_expense.html`
- `tests/test_edit_expense.py`

The new page reuses `static/css/add_expense.css`; no new stylesheet is needed.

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
- Use `_is_logged_in()` for the access check
- Take `user_id` from the session only, and the expense id from the URL only;
  ignore any such fields in the form
- Check ownership before validating input, so another user's id returns 404 even
  when the submitted data is invalid
- Validate with the existing `_validate_expense()` after trimming whitespace; do
  not write a second copy of the rules. An empty description is stored as `NULL`
- An edit must not change `id`, `user_id` or `created_at`
- Do not implement the delete stub (Step 9)
- Follow the existing forms: no CSRF tokens in this step
- Tests use a temporary database, never `expense_tracker.db`

The transaction list shows only the 10 newest expenses. An older one is reached
by narrowing the date filter; pagination is out of scope.

## Definition of done
Log in as `demo@spendly.com` / `demo123`.

- [ ] Every row in the transaction list has an "Edit" link
- [ ] "Edit" opens the form with that expense's amount, category, date and
      description filled in
- [ ] Saving a changed amount redirects to `/profile`, and the row, total and
      category breakdown show the new value
- [ ] Changing the category or date moves the expense correctly in the breakdown,
      the list and a filtered view
- [ ] Saving without changes leaves the expense as it was
- [ ] Clearing the description saves, and the list shows "—"
- [ ] The transaction count does not change after an edit
- [ ] A missing, zero, negative, non-numeric or three-decimal amount, an unknown
      category, an invalid date or a description over 200 characters shows an
      error and changes nothing
- [ ] After an error the form keeps the entered values
- [ ] "Cancel" returns to the profile page without changing anything
- [ ] Visiting the edit URL while logged out redirects to `/login`
- [ ] Editing a nonexistent id, or another user's expense, returns 404 and
      changes nothing
- [ ] The form and the transaction table are usable on a narrow (mobile-width)
      screen
- [ ] `pytest` passes

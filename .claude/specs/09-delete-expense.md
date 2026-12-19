# Spec: Delete Expense

## Overview
Replace the `GET /expenses/<id>/delete` stub with a confirmation page and a
delete action so a logged-in user can remove an expense they recorded by mistake
or twice. Steps 7 and 8 added creating and editing expenses; this step completes
that set. Deletion is permanent, so a `GET` only asks for confirmation and the
row is removed only by a `POST`.

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`)
- Step 3: Login / Logout (`session["user_id"]`)
- Step 5: Backend routes for the profile page (the transaction list)
- Step 6: Date filter on the profile page (reaches older expenses)
- Step 8: Edit expense (`get_expense()`, the ownership rule, the row actions)

## Routes
- `GET /expenses/<int:id>/delete` — show the expense and ask for confirmation;
  changes nothing — logged-in, owner only
- `POST /expenses/<int:id>/delete` — delete the expense, redirect to `profile` —
  logged-in, owner only

A logged-out visitor is redirected to `login` for both methods, and nothing is
deleted. An id that does not exist and an id that belongs to another user both
return 404 (`abort(404)`), so the response does not reveal which ids are taken.
Repeating a delete therefore returns 404.

## Database changes
No database changes. No table references `expenses`, so a row can be removed
directly.

Changes to `database/db.py`:
- `delete_expense(expense_id, user_id)` — new; deletes one row in a transaction,
  with both `id` and `user_id` in the `WHERE` clause, and returns `True` if a row
  was deleted

The existing `get_expense(expense_id, user_id)` supplies the confirmation page
and the ownership check.

The route function in `app.py` is also named `delete_expense`, so the helper must
not be imported under that bare name (for example, import it as
`delete_expense as delete_expense_row`). The endpoint name stays
`delete_expense`.

## Templates
- **Create:** `templates/delete_expense.html`
  - Heading that asks the user to confirm, and a note that this cannot be undone
  - The expense's date, category, amount (₹, 2 decimal places) and description
    ("—" when empty)
  - Form with `method="post"` and action
    `url_for('delete_expense', id=...)`
  - "Delete expense" submit button styled as a destructive action, and a
    "Cancel" link to `url_for('profile')`
- **Modify:** `templates/profile.html` — add a "Delete" link next to "Edit" on
  every row of the transaction table, using
  `url_for('delete_expense', id=t.id)`. Each link must say which expense it
  deletes (through `aria-label`, as the edit link does).

## Files to change
- `app.py` — implement `delete_expense` for GET and POST, move it out of the
  placeholder section, import the new helper
- `database/db.py` — add `delete_expense()`
- `templates/profile.html` — delete link
- `static/css/profile.css` — styles for the delete link
- `CLAUDE.md` — mark `/expenses/<id>/delete` as implemented (GET and POST) in the
  route table, and add `delete_expense.css` to the architecture tree

## Files to create
- `templates/delete_expense.html`
- `static/css/delete_expense.css`
- `tests/test_delete_expense.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values (destructive styling uses
  `--danger` and `--danger-light`)
- All templates extend `base.html`
- No inline styles, no inline `<style>` tags, no JavaScript (no `confirm()`
  dialog; the confirmation page replaces it)
- DB logic stays in `database/db.py`
- Use `url_for()` for every internal link and redirect
- Use `_is_logged_in()` for the access check
- A `GET` request must never delete anything
- Take `user_id` from the session only, and the expense id from the URL only;
  ignore any such fields in the form
- If the `POST` deletes no row, return 404
- The confirmation page may load `add_expense.css` for the shared form layout;
  delete-specific styles go in `delete_expense.css`
- Follow the existing forms: no CSRF tokens in this step
- Tests use a temporary database, never `expense_tracker.db`

Soft delete, undo and bulk delete are out of scope.

## Definition of done
Log in as `demo@spendly.com` / `demo123`.

- [ ] Every row in the transaction list has "Edit" and "Delete" links
- [ ] "Delete" opens a page showing that expense's date, category, amount and
      description, and nothing is deleted yet
- [ ] "Cancel" returns to the profile page and the expense is still there
- [ ] Confirming redirects to `/profile` and the row is gone
- [ ] The total, transaction count, top category and category breakdown reflect
      the deletion
- [ ] Only the chosen expense is removed
- [ ] Deleting the last expense of a category removes it from the breakdown
- [ ] Deleting every expense shows "No expenses yet." with a total of ₹0.00
- [ ] Visiting the delete URL, or posting to it, while logged out redirects to
      `/login` and deletes nothing
- [ ] A nonexistent id, or another user's expense, returns 404 for both methods
      and deletes nothing
- [ ] Submitting the same delete twice returns 404 the second time
- [ ] The confirmation page and the transaction table are usable on a narrow
      (mobile-width) screen
- [ ] `pytest` passes

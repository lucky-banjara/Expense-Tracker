# Spec: Date Filter for Profile Page

## Overview
Step 5 connected the `/profile` page to real data, but it always covers a user's
whole history. This step adds a From / To date filter so the user can narrow the
summary stats, transaction list and category breakdown to a period of their
choice. The filter is a plain HTML `GET` form, so a filtered view can be
bookmarked or reloaded and needs no JavaScript.

## Depends on
- Step 1: Database setup (`expenses.date` stored as `YYYY-MM-DD` text)
- Step 3: Login / Logout (`session["user_id"]`)
- Step 4: Profile page design
- Step 5: Backend routes for the profile page (query helpers in `database/db.py`)

## Routes
No new routes. The existing route is extended:
- `GET /profile?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` — profile page
  limited to the date range — logged-in

Behaviour of the two query parameters:
- Both are optional. A missing or empty value means no bound on that side.
- Both bounds are inclusive.
- With neither set, the page behaves exactly as it does today.
- A value that is not a real `YYYY-MM-DD` date, or a `start_date` later than
  `end_date`, is rejected: the page shows an error message, displays unfiltered
  data and returns status 400.

Quick ranges: "This month", "Last 3 months" and "Last 6 months" sit beside the
date fields. Each is a link that sets both parameters to whole calendar months,
ending with the current one (so "Last 3 months" in December is 1 October to 31
December). The matching link is highlighted. "Clear" returns to all time.

## Database changes
No database changes. `expenses.date` already holds ISO `YYYY-MM-DD` strings,
which compare correctly as text.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - Add a filter form (`method="get"`, action `url_for('profile')`) between the
    top row and the grid, with labelled `type="date"` inputs named `start_date`
    and `end_date` and an "Apply" button.
  - Show a "Clear" link to `url_for('profile')` when a filter is active.
  - Keep the submitted values in the inputs after submitting, including when
    they are rejected.
  - Show the error message when the input is rejected.
  - When a filter is active and nothing matches, the empty states read
    "No expenses in this date range." instead of "No expenses yet."
  - The stats cards sit above the form but also reflect the filter. The user
    info card never changes.

## Files to change
- `app.py` — read and validate `start_date` / `end_date` in a small helper (in
  the style of `_validate_registration`) and pass the range to the three query
  helpers and the values to the template
- `database/db.py` — add optional `start_date=None, end_date=None` arguments to
  `get_summary_stats()`, `get_recent_transactions()` and
  `get_category_breakdown()`
- `templates/profile.html` — filter form, error message, empty states
- `static/css/profile.css` — filter form styles, including the mobile layout
- `CLAUDE.md` — note the date filter on the `GET /profile` row of the route table

## Files to create
- `tests/test_profile_date_filter.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. Keep the SQL static for optional bounds, e.g.
  `AND (? IS NULL OR date >= ?) AND (? IS NULL OR date <= ?)`; never build SQL
  with f-strings or string formatting
- Passwords hashed with werkzeug (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles and no inline `<style>` tags
- No JavaScript is needed for this feature
- DB logic stays in `database/db.py`
- `date.fromisoformat()` accepts forms such as `20260101` on Python 3.11+, so
  also require the value to be in `YYYY-MM-DD` form
- The new helper arguments default to `None` so existing callers and tests keep
  working unchanged
- The transaction list keeps its existing limit of 10, applied after filtering;
  stats and breakdown cover every expense in the range
- Category percentages must still sum to 100 within the filtered range
- Always filter by the session's `user_id`
- Currency is always ₹

## Definition of done
The seed expenses fall on days 1–26 of the month in which the database was first
seeded. "Seed month" below means that month. Log in as `demo@spendly.com` /
`demo123`.

- [ ] `/profile` with no filter shows ₹6,140.50, 8 transactions and top category Shopping
- [ ] From day 1 to day 10 of the seed month shows ₹3,020.00, 4 transactions and top category Bills
- [ ] In that range the breakdown is Bills 61%, Health 20%, Food 15%, Transport 4%
- [ ] Setting From and To both to day 22 of the seed month shows only "Gift wrapping" (₹250.00)
- [ ] Setting only From to day 18 shows 3 transactions (₹2,770.50)
- [ ] Setting only To to day 4 shows 2 transactions (₹570.00)
- [ ] A range with no expenses shows ₹0.00, 0 transactions, "—" and the "No expenses in this date range." message
- [ ] A From date later than the To date shows an error and the unfiltered data
- [ ] Visiting `/profile?start_date=banana` shows an error, not a crash
- [ ] The chosen dates stay filled in after applying, and survive a page reload
- [ ] "Clear" returns to the unfiltered page
- [ ] "This month", "Last 3 months" and "Last 6 months" fill in both dates,
      filter the page and highlight the chosen link
- [ ] Visiting a filtered URL while logged out redirects to `/login`
- [ ] The form is usable on a narrow (mobile-width) screen
- [ ] `pytest` passes, including the existing profile tests

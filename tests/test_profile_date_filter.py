"""Tests for Step 6: the date filter on the profile page."""

import datetime
import re
import sqlite3

import pytest

import database.db as db

SEED_TODAY = datetime.date(2026, 3, 15)


class FixedDate(datetime.date):
    @classmethod
    def today(cls):
        return SEED_TODAY


def make_user(name="Filter User", email="filter@example.com"):
    return db.create_user(name, email, "password123")


def add_expenses(user_id, rows):
    """Insert (amount, category, date, description) tuples."""
    conn = sqlite3.connect(db.DB_PATH)
    with conn:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(user_id, *row) for row in rows],
        )
    conn.close()


def login(client, email="filter@example.com", password="password123"):
    client.post("/login", data={"email": email, "password": password})


def get_profile(client, **params):
    response = client.get("/profile", query_string=params)
    return response, response.get_data(as_text=True)


@pytest.fixture
def seeded(client, monkeypatch):
    """A client logged in as the demo user, seeded into March 2026."""
    monkeypatch.setattr(db, "date", FixedDate)
    db.seed_db()
    login(client, "demo@spendly.com", "demo123")
    return client


def assert_stats(html, total, count, top):
    for value in (total, count, top):
        assert f'<span class="pf-stat-value">{value}</span>' in html


@pytest.mark.parametrize(
    "params, total, count, top",
    [
        ({}, "₹6,140.50", 8, "Shopping"),
        ({"start_date": "2026-03-01", "end_date": "2026-03-10"}, "₹3,020.00", 4, "Bills"),
        ({"start_date": "2026-03-22", "end_date": "2026-03-22"}, "₹250.00", 1, "Other"),
        ({"start_date": "2026-03-18"}, "₹2,770.50", 3, "Shopping"),
        ({"end_date": "2026-03-04"}, "₹570.00", 2, "Food"),
    ],
)
def test_seed_figures(seeded, params, total, count, top):
    response, html = get_profile(seeded, **params)
    assert response.status_code == 200
    assert_stats(html, total, count, top)


def test_filtered_breakdown_and_table(seeded):
    _, html = get_profile(seeded, start_date="2026-03-01", end_date="2026-03-10")
    assert html.count('class="pf-breakdown-row"') == 4
    for pct in (61, 20, 15, 4):
        assert f'<span class="pf-breakdown-percent">{pct}%</span>' in html
    assert "Electricity bill" in html
    assert "New shoes" not in html


def test_empty_range(seeded):
    response, html = get_profile(seeded, start_date="2030-01-01")
    assert response.status_code == 200
    assert_stats(html, "₹0.00", 0, "—")
    assert html.count("No expenses in this date range.") == 2
    assert "No expenses yet." not in html


def test_empty_parameters_mean_no_filter(seeded):
    response, html = get_profile(seeded, start_date="", end_date="")
    assert response.status_code == 200
    assert_stats(html, "₹6,140.50", 8, "Shopping")
    assert ">Clear</a>" not in html


@pytest.mark.parametrize(
    "params",
    [
        {"start_date": "banana"},
        {"end_date": "2026-02-30"},
        {"start_date": "20260301"},
        {"start_date": "2026-W10-1"},
        {"start_date": " "},
        {"start_date": "2026-03-01", "end_date": "banana"},
        {"start_date": "2026-03-10", "end_date": "2026-03-01"},
    ],
)
def test_rejected_input_shows_error_and_unfiltered_data(seeded, params):
    response, html = get_profile(seeded, **params)
    assert response.status_code == 400
    assert 'role="alert"' in html
    assert ">Clear</a>" in html
    assert_stats(html, "₹6,140.50", 8, "Shopping")


@pytest.mark.parametrize(
    "start, end", [("2026-03-01", "2026-03-10"), ("2026-03-10", "2026-03-01")]
)
def test_inputs_keep_submitted_values(seeded, start, end):
    _, html = get_profile(seeded, start_date=start, end_date=end)
    assert f'name="start_date" value="{start}"' in html
    assert f'name="end_date" value="{end}"' in html
    assert ">Clear</a>" in html


def test_logged_out_filtered_url_redirects_to_login(client):
    response, _ = get_profile(client, start_date="banana")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_other_users_expenses_are_excluded(client):
    mine = make_user()
    other = make_user("Other", "other@example.com")
    add_expenses(mine, [(10, "Food", "2026-03-05", "Mine")])
    add_expenses(other, [(99, "Bills", "2026-03-05", "Theirs")])
    login(client)

    _, html = get_profile(client, start_date="2026-03-01", end_date="2026-03-31")

    assert_stats(html, "₹10.00", 1, "Food")
    assert "Theirs" not in html


def test_limit_applies_after_filtering(client):
    user_id = make_user()
    add_expenses(
        user_id,
        [(1, "Food", f"2026-03-{day:02d}", f"march-{day:02d}") for day in range(1, 13)]
        + [(500, "Bills", "2026-04-01", "april")] * 10,
    )
    login(client)

    _, html = get_profile(client, end_date="2026-03-31")

    assert_stats(html, "₹12.00", 12, "Food")
    assert html.count('<td class="pf-date">') == 10
    assert "march-03" in html
    assert "march-02" not in html


@pytest.mark.parametrize(
    "bounds, expected",
    [
        ({"start_date": "2026-03-02"}, 5),
        ({"end_date": "2026-03-02"}, 3),
        ({"start_date": "2026-03-02", "end_date": "2026-03-02"}, 2),
    ],
)
def test_helpers_use_inclusive_bounds(client, bounds, expected):
    user_id = make_user()
    add_expenses(
        user_id,
        [
            (1, "Food", "2026-03-01", "a"),
            (2, "Food", "2026-03-02", "b"),
            (3, "Food", "2026-03-03", "c"),
        ],
    )

    assert db.get_summary_stats(user_id, **bounds)["total_spent"] == expected
    transactions = db.get_recent_transactions(user_id, **bounds)
    assert sum(t["amount"] for t in transactions) == expected
    assert db.get_category_breakdown(user_id, **bounds)[0]["amount"] == expected


def preset_links(html):
    """Return (href, other attributes, label) for each quick range link."""
    nav = re.search(r'<nav class="pf-presets".*?</nav>', html, re.S).group(0)
    return re.findall(r'<a href="([^"]+)"([^>]*)>([^<]+)</a>', nav)


@pytest.mark.parametrize(
    "today, end, starts",
    [
        ((2026, 12, 13), "2026-12-31", ["2026-12-01", "2026-10-01", "2026-07-01"]),
        ((2026, 2, 28), "2026-02-28", ["2026-02-01", "2025-12-01", "2025-09-01"]),
        ((2028, 2, 1), "2028-02-29", ["2028-02-01", "2027-12-01", "2027-09-01"]),
    ],
)
def test_preset_ranges(app_module, today, end, starts):
    presets = app_module._date_presets(datetime.date(*today))

    assert [p["label"] for p in presets] == [
        "This month",
        "Last 3 months",
        "Last 6 months",
    ]
    assert [p["start_date"] for p in presets] == starts
    assert {p["end_date"] for p in presets} == {end}


def test_preset_links_filter_and_mark_the_active_one(
    client, app_module, monkeypatch
):
    monkeypatch.setattr(app_module, "date", FixedDate)
    user_id = make_user()
    add_expenses(
        user_id,
        [
            (1, "Food", "2026-03-31", "a"),
            (2, "Food", "2026-01-01", "b"),
            (4, "Food", "2025-10-01", "c"),
            (8, "Food", "2025-09-30", "d"),
        ],
    )
    login(client)

    _, html = get_profile(client)
    links = preset_links(html)
    assert [label for _, _, label in links] == [
        "This month",
        "Last 3 months",
        "Last 6 months",
    ]
    assert "aria-current" not in html

    for (href, _, label), total, count in zip(
        links, ["₹1.00", "₹3.00", "₹7.00"], [1, 2, 3]
    ):
        html = client.get(href.replace("&amp;", "&")).get_data(as_text=True)
        assert_stats(html, total, count, "Food")
        active = [name for _, attrs, name in preset_links(html) if "aria-current" in attrs]
        assert active == [label]

    # Sharing only one bound with a preset highlights nothing.
    for start, end in [("2026-03-01", "2026-03-15"), ("2026-02-01", "2026-03-31")]:
        _, html = get_profile(client, start_date=start, end_date=end)
        assert "aria-current" not in html

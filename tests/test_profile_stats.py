"""Tests for get_summary_stats() and the stats shown on /profile."""

import sqlite3

import database.db as db


def make_user(email="stats@example.com", password="secret123"):
    return db.create_user("Stats User", email, password)


def add_expenses(user_id, expenses):
    """Insert (amount, category) pairs for a user."""
    conn = sqlite3.connect(db.DB_PATH)
    try:
        with conn:
            conn.executemany(
                """
                INSERT INTO expenses (user_id, amount, category, date, description)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (user_id, amount, category, "2026-12-01", "test")
                    for amount, category in expenses
                ],
            )
    finally:
        conn.close()


def login(client, email="stats@example.com", password="secret123"):
    return client.post("/login", data={"email": email, "password": password})


def test_totals_count_and_top_category(client):
    user_id = make_user()
    add_expenses(user_id, [(100.0, "Food"), (250.5, "Bills"), (50.0, "Food")])
    stats = db.get_summary_stats(user_id)
    assert stats == {
        "total_spent": 400.5,
        "transaction_count": 3,
        "top_category": "Bills",
    }


def test_top_category_uses_category_sum_not_single_largest(client):
    user_id = make_user()
    add_expenses(
        user_id,
        [(500.0, "Shopping"), (300.0, "Food"), (300.0, "Food")],
    )
    assert db.get_summary_stats(user_id)["top_category"] == "Food"


def test_top_category_tie_broken_by_name(client):
    user_id = make_user()
    add_expenses(user_id, [(200.0, "Transport"), (200.0, "Bills")])
    assert db.get_summary_stats(user_id)["top_category"] == "Bills"


def test_empty_user_gets_zero_stats(client):
    user_id = make_user()
    assert db.get_summary_stats(user_id) == {
        "total_spent": 0,
        "transaction_count": 0,
        "top_category": "—",
    }


def test_other_users_expenses_excluded(client):
    user_id = make_user()
    other_id = make_user(email="other@example.com")
    add_expenses(user_id, [(10.0, "Food")])
    add_expenses(other_id, [(999.0, "Shopping"), (1.0, "Food")])
    assert db.get_summary_stats(user_id) == {
        "total_spent": 10.0,
        "transaction_count": 1,
        "top_category": "Food",
    }


def test_total_is_rounded_to_two_places(client):
    user_id = make_user()
    add_expenses(user_id, [(0.1, "Food"), (0.2, "Food")])
    assert db.get_summary_stats(user_id)["total_spent"] == 0.3


def test_profile_page_shows_stats(client):
    user_id = make_user()
    add_expenses(
        user_id,
        [(1850.0, "Bills"), (4000.0, "Shopping"), (290.5, "Food")],
    )
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert '<span class="pf-stat-value">₹6,140.50</span>' in html
    assert '<span class="pf-stat-value">3</span>' in html
    assert '<span class="pf-stat-value">Shopping</span>' in html


def test_profile_page_shows_zero_stats_for_empty_user(client):
    make_user()
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert '<span class="pf-stat-value">₹0.00</span>' in html
    assert '<span class="pf-stat-value">0</span>' in html
    assert '<span class="pf-stat-value">—</span>' in html

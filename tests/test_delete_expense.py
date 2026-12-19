"""Tests for Step 9: deleting an expense."""

import pytest

from database import db


def _rows():
    conn = db.get_db()
    try:
        rows = conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@pytest.fixture
def owner(client):
    user_id = db.create_user("Asha", "asha@example.com", "password123")
    client.post(
        "/login", data={"email": "asha@example.com", "password": "password123"}
    )
    return user_id


@pytest.fixture
def expense_id(owner):
    return db.create_expense(owner, 1200.5, "Food", "2026-03-01", "Lunch")


@pytest.fixture
def other_id(client):
    user_id = db.create_user("Ravi", "ravi@example.com", "password123")
    return db.create_expense(user_id, 500.0, "Bills", "2026-03-02", "Rent")


def _url(expense_id):
    return f"/expenses/{expense_id}/delete"


@pytest.mark.parametrize("method", ["get", "post"])
def test_logged_out_redirects_to_login(client, other_id, method):
    before = _rows()
    response = getattr(client, method)(_url(other_id))
    assert response.status_code == 302
    assert response.location.endswith("/login")
    assert _rows() == before


def test_get_asks_for_confirmation_and_deletes_nothing(client, expense_id):
    before = _rows()
    response = client.get(_url(expense_id))
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    for text in (
        "cannot be undone",
        "2026-03-01",
        "Food",
        "₹1,200.50",
        "Lunch",
        f'method="post" action="{_url(expense_id)}"',
        'href="/profile" class="btn-ghost">Cancel',
    ):
        assert text in page
    assert _rows() == before


def test_empty_description_shows_dash(client, owner):
    new_id = db.create_expense(owner, 10.0, "Other", "2026-03-01", None)
    page = client.get(_url(new_id)).get_data(as_text=True)
    assert "<dd>—</dd>" in page
    assert "None" not in page


def test_post_deletes_only_that_expense(client, owner, expense_id, other_id):
    db.create_expense(owner, 30.0, "Transport", "2026-03-01", "Bus")
    expected = [row for row in _rows() if row["id"] != expense_id]
    response = client.post(_url(expense_id))
    assert response.status_code == 302
    assert response.location.endswith("/profile")
    assert _rows() == expected


@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("target", ["other", 999999, 2**70])
def test_unknown_or_foreign_id_is_404(client, owner, other_id, method, target):
    before = _rows()
    target_id = other_id if target == "other" else target
    assert getattr(client, method)(_url(target_id)).status_code == 404
    assert _rows() == before


def test_repeating_a_delete_is_404(client, expense_id):
    assert client.post(_url(expense_id)).status_code == 302
    assert client.post(_url(expense_id)).status_code == 404


def test_forged_form_fields_are_ignored(client, expense_id, other_id):
    client.post(_url(expense_id), data={"id": other_id, "user_id": 999})
    assert [row["id"] for row in _rows()] == [other_id]


def test_delete_helper_return_values(owner, expense_id):
    assert db.delete_expense(expense_id, owner + 1) is False
    assert db.delete_expense(2**70, owner) is False
    assert db.delete_expense(expense_id, owner) is True
    assert db.delete_expense(expense_id, owner) is False


def test_profile_has_a_delete_link_per_row(client, owner, expense_id):
    second = db.create_expense(owner, 30.0, "Transport", "2026-03-02", None)
    page = client.get("/profile").get_data(as_text=True)
    assert page.count('class="pf-delete"') == 2
    for target in (expense_id, second):
        assert f'href="{_url(target)}"' in page
    assert 'aria-label="Delete Food expense of ₹1,200.50 on 2026-03-01: Lunch"' in page


def test_profile_totals_follow_deletes(client, owner, expense_id):
    second = db.create_expense(owner, 30.0, "Transport", "2026-03-02", "Bus")

    client.post(_url(expense_id))
    assert db.get_summary_stats(owner) == {
        "total_spent": 30.0,
        "transaction_count": 1,
        "top_category": "Transport",
    }
    assert [c["name"] for c in db.get_category_breakdown(owner)] == ["Transport"]

    client.post(_url(second))
    page = client.get("/profile").get_data(as_text=True)
    assert "No expenses yet." in page
    assert "₹0.00" in page

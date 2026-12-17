"""Tests for Step 7: GET and POST /expenses/add."""

from datetime import date

import pytest

import database.db as db

VALID = {
    "amount": "125.50",
    "category": "Food",
    "date": "2026-03-05",
    "description": "Lunch",
}


def login(client, email="alice@example.com"):
    user_id = db.create_user("Test User", email, "password123")
    client.post("/login", data={"email": email, "password": "password123"})
    return user_id


def expenses():
    conn = db.get_db()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM expenses")]
    finally:
        conn.close()


def post(client, **changes):
    return client.post("/expenses/add", data={**VALID, **changes})


@pytest.mark.parametrize("method", ["get", "post"])
def test_logged_out_is_redirected_and_writes_nothing(client, method):
    response = getattr(client, method)("/expenses/add")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert expenses() == []


def test_form_has_today_and_every_category(client):
    login(client)
    html = client.get("/expenses/add").get_data(as_text=True)
    assert f'value="{date.today().isoformat()}"' in html
    for category in db.CATEGORIES:
        assert f'<option value="{category}"' in html


def test_valid_expense_is_saved_and_shown(client):
    user_id = login(client)
    response = post(client, date="2099-01-01")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")
    [row] = expenses()
    assert (row["user_id"], row["amount"], row["category"]) == (user_id, 125.5, "Food")
    assert (row["date"], row["description"]) == ("2099-01-01", "Lunch")
    assert db.get_summary_stats(user_id)["total_spent"] == 125.5
    assert db.get_category_breakdown(user_id)[0]["name"] == "Food"
    html = client.get("/profile").get_data(as_text=True)
    assert "Lunch" in html and "₹125.50" in html


@pytest.mark.parametrize("description", ["", "   "])
def test_blank_description_is_null_and_shows_dash(client, description):
    login(client)
    assert post(client, description=description).status_code == 302
    assert expenses()[0]["description"] is None
    html = client.get("/profile").get_data(as_text=True)
    assert "<td>—</td>" in html
    assert "<td>None</td>" not in html


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": value}
        for value in ["", "0", "-5", "abc", "1.234", "nan", "inf", "1e3", "10000000.01"]
    ]
    + [
        {"category": ""},
        {"category": "Travel"},
        {"date": ""},
        {"date": "20260305"},
        {"date": "2026-02-30"},
        {"description": "x" * 201},
    ],
)
def test_invalid_input_returns_400_and_saves_nothing(client, changes):
    login(client)
    response = post(client, **changes)
    assert response.status_code == 400
    assert 'role="alert"' in response.get_data(as_text=True)
    assert expenses() == []


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": "10000000"},
        {"amount": "0.01"},
        {"amount": ".5"},
        {"description": "x" * 200},
    ],
)
def test_limits_are_accepted(client, changes):
    login(client)
    assert post(client, **changes).status_code == 302
    assert len(expenses()) == 1


def test_input_is_trimmed(client):
    login(client)
    post(client, amount=" 12 ", category=" Food ", description="  Tea  ")
    [row] = expenses()
    assert (row["amount"], row["category"], row["description"]) == (12.0, "Food", "Tea")


def test_values_are_kept_after_an_error(client):
    login(client)
    html = post(client, amount="-5").get_data(as_text=True)
    assert 'value="-5"' in html
    assert '<option value="Food" selected>' in html
    assert 'value="2026-03-05"' in html
    assert 'value="Lunch"' in html


def test_empty_date_is_not_refilled_after_an_error(client):
    login(client)
    html = post(client, date="").get_data(as_text=True)
    assert f'value="{date.today().isoformat()}"' not in html


def test_user_id_comes_from_the_session(client):
    other = db.create_user("Other", "bob@example.com", "password123")
    mine = login(client)
    post(client, user_id=str(other))
    assert expenses()[0]["user_id"] == mine
    assert db.get_recent_transactions(other) == []

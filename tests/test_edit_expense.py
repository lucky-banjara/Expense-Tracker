"""Tests for Step 8: editing an expense."""

import pytest

from database import db

VALID = {
    "amount": "99.50",
    "category": "Health",
    "date": "2026-03-05",
    "description": "Vitamins",
}


def _query(sql, params=()):
    conn = db.get_db()
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _rows():
    return _query("SELECT * FROM expenses ORDER BY id")


@pytest.fixture
def owner(client):
    user_id = db.create_user("Asha", "asha@example.com", "password123")
    client.post(
        "/login", data={"email": "asha@example.com", "password": "password123"}
    )
    return user_id


@pytest.fixture
def expense_id(owner):
    return db.create_expense(owner, 120.0, "Food", "2026-03-01", "Lunch")


@pytest.fixture
def other_id(client):
    user_id = db.create_user("Ravi", "ravi@example.com", "password123")
    return db.create_expense(user_id, 500.0, "Bills", "2026-03-02", "Rent")


def _url(expense_id):
    return f"/expenses/{expense_id}/edit"


@pytest.mark.parametrize("method", ["get", "post"])
def test_logged_out_redirects_and_writes_nothing(client, other_id, method):
    before = _rows()
    data = VALID if method == "post" else None
    response = getattr(client, method)(_url(other_id), data=data)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert _rows() == before


def test_form_is_prefilled(client, expense_id):
    page = client.get(_url(expense_id)).get_data(as_text=True)
    assert f'action="{_url(expense_id)}"' in page
    assert 'value="120.00"' in page
    assert '<option value="Food" selected>' in page
    assert 'value="2026-03-01"' in page
    assert 'value="Lunch"' in page
    assert "Save changes" in page


def test_missing_description_is_shown_empty(client, owner):
    expense_id = db.create_expense(owner, 5.0, "Other", "2026-03-01", None)
    page = client.get(_url(expense_id)).get_data(as_text=True)
    assert "None" not in page


def test_valid_update_changes_only_the_editable_columns(client, owner, expense_id):
    before = _rows()[0]
    response = client.post(_url(expense_id), data=VALID)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")
    assert _rows() == [
        {
            **before,
            "amount": 99.5,
            "category": "Health",
            "date": "2026-03-05",
            "description": "Vitamins",
        }
    ]
    assert db.get_summary_stats(owner) == {
        "total_spent": 99.5,
        "transaction_count": 1,
        "top_category": "Health",
    }
    assert db.get_category_breakdown(owner) == [
        {"name": "Health", "amount": 99.5, "pct": 100}
    ]


def test_saving_unchanged_values_keeps_the_row(client, expense_id):
    before = _rows()
    client.post(
        _url(expense_id),
        data={
            "amount": "120.00",
            "category": "Food",
            "date": "2026-03-01",
            "description": "Lunch",
        },
    )
    assert _rows() == before


def test_input_is_trimmed_and_blank_description_is_null(client, expense_id):
    client.post(
        _url(expense_id), data={**VALID, "amount": " 10 ", "description": "   "}
    )
    row = _rows()[0]
    assert row["amount"] == 10.0
    assert row["description"] is None


@pytest.mark.parametrize(
    "field, value",
    [
        ("amount", ""),
        ("amount", "0"),
        ("amount", "-5"),
        ("amount", "abc"),
        ("amount", "1.234"),
        ("category", "Travel"),
        ("date", "2026-02-30"),
        ("description", "x" * 201),
    ],
)
def test_invalid_input_changes_nothing(client, expense_id, field, value):
    before = _rows()
    response = client.post(_url(expense_id), data={**VALID, field: value})
    page = response.get_data(as_text=True)
    assert response.status_code == 400
    assert 'role="alert"' in page
    kept = "description" if field != "description" else "amount"
    assert f'value="{VALID[kept]}"' in page
    assert _rows() == before


@pytest.mark.parametrize("target", ["other", 999999, 2**70])
@pytest.mark.parametrize(
    "method, data",
    [("get", None), ("post", VALID), ("post", {**VALID, "amount": "bad"})],
)
def test_unknown_or_foreign_expense_is_404(
    client, owner, other_id, target, method, data
):
    before = _rows()
    target_id = other_id if target == "other" else target
    response = getattr(client, method)(_url(target_id), data=data)
    assert response.status_code == 404
    assert _rows() == before


def test_forged_ids_in_the_form_are_ignored(client, owner, expense_id, other_id):
    other_before = _rows()[1]
    client.post(
        _url(expense_id), data={**VALID, "id": other_id, "user_id": 9999}
    )
    mine, other = _rows()
    assert (mine["id"], mine["user_id"]) == (expense_id, owner)
    assert other == other_before


def test_update_expense_refuses_the_wrong_owner(owner, other_id):
    before = _rows()
    assert db.update_expense(other_id, owner, 1.0, "Food", "2026-01-01", None) is False
    assert _rows() == before


def test_every_transaction_has_an_edit_link(client, owner, expense_id):
    second = db.create_expense(owner, 30.0, "Transport", "2026-03-02", None)
    page = client.get("/profile").get_data(as_text=True)
    for item in (expense_id, second):
        assert f'href="{_url(item)}"' in page
    assert page.count('class="pf-edit"') == 2


def test_profile_and_filtered_view_show_the_edit(client, expense_id):
    client.post(_url(expense_id), data={**VALID, "description": ""})
    page = client.get(
        "/profile?start_date=2026-03-05&end_date=2026-03-05"
    ).get_data(as_text=True)
    assert "₹99.50" in page
    assert "badge-health" in page
    assert "<td>—</td>" in page
    old = client.get(
        "/profile?start_date=2026-03-01&end_date=2026-03-01"
    ).get_data(as_text=True)
    assert "No expenses in this date range." in old


def test_form_keeps_every_value_after_an_error(client, expense_id):
    page = client.post(
        _url(expense_id), data={**VALID, "amount": "1.234"}
    ).get_data(as_text=True)
    assert 'value="1.234"' in page
    assert '<option value="Health" selected>' in page
    assert 'value="2026-03-05"' in page
    assert 'value="Vitamins"' in page


def test_cancel_links_to_the_profile(client, expense_id):
    page = client.get(_url(expense_id)).get_data(as_text=True)
    assert 'href="/profile" class="btn-ghost">Cancel</a>' in page

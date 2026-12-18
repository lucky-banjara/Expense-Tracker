import re
import sqlite3

import database.db as db

PASSWORD = "secret123"


def make_user(name="Alice", email="alice@example.com"):
    return db.create_user(name, email, PASSWORD)


def user_id_for(email):
    return db.get_user_by_email(email)["id"]


def add_expenses(user_id, rows):
    """Insert (amount, category, date, description) tuples for user_id."""
    conn = sqlite3.connect(db.DB_PATH)
    try:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(user_id, *row) for row in rows],
        )
        conn.commit()
    finally:
        conn.close()


def login(client, email="alice@example.com"):
    return client.post("/login", data={"email": email, "password": PASSWORD})


def test_newest_first_with_id_tiebreak(client):
    make_user()
    uid = user_id_for("alice@example.com")
    add_expenses(uid, [
        (10.0, "Food", "2026-01-05", "old"),
        (20.0, "Bills", "2026-03-01", "newest-first-insert"),
        (30.0, "Transport", "2026-03-01", "newest-second-insert"),
        (40.0, "Health", "2026-02-10", "middle"),
    ])
    result = db.get_recent_transactions(uid)
    assert [t["description"] for t in result] == [
        "newest-second-insert",
        "newest-first-insert",
        "middle",
        "old",
    ]


def test_default_limit_is_ten(client):
    make_user()
    uid = user_id_for("alice@example.com")
    add_expenses(uid, [
        (float(i), "Food", f"2026-01-{i:02d}", f"item {i}") for i in range(1, 16)
    ])
    result = db.get_recent_transactions(uid)
    assert len(result) == 10
    assert result[0]["description"] == "item 15"
    assert result[-1]["description"] == "item 6"


def test_explicit_limit(client):
    make_user()
    uid = user_id_for("alice@example.com")
    add_expenses(uid, [
        (float(i), "Food", f"2026-01-{i:02d}", f"item {i}") for i in range(1, 6)
    ])
    result = db.get_recent_transactions(uid, limit=3)
    assert [t["description"] for t in result] == ["item 5", "item 4", "item 3"]


def test_empty_for_user_without_expenses(client):
    make_user()
    uid = user_id_for("alice@example.com")
    assert db.get_recent_transactions(uid) == []


def test_other_users_excluded(client):
    make_user()
    make_user("Bob", "bob@example.com")
    alice = user_id_for("alice@example.com")
    bob = user_id_for("bob@example.com")
    add_expenses(alice, [(5.0, "Food", "2026-01-01", "alice lunch")])
    add_expenses(bob, [(99.0, "Shopping", "2026-06-01", "bob shoes")])
    result = db.get_recent_transactions(alice)
    assert [t["description"] for t in result] == ["alice lunch"]


def test_dict_shape_and_amount(client):
    make_user()
    uid = user_id_for("alice@example.com")
    add_expenses(uid, [(12.345, "Food", "2026-01-01", "snack")])
    result = db.get_recent_transactions(uid)
    assert len(result) == 1
    item = result[0]
    assert type(item) is dict
    assert set(item) == {"id", "date", "description", "category", "amount"}
    assert item == {
        "id": 1,
        "date": "2026-01-01",
        "description": "snack",
        "category": "Food",
        "amount": round(12.345, 2),
    }
    assert isinstance(item["amount"], float)


def test_profile_renders_transactions_newest_first(client):
    make_user()
    uid = user_id_for("alice@example.com")
    add_expenses(uid, [
        (1250.5, "Food", "2026-01-05", "Groceries"),
        (3000.0, "Bills", "2026-03-01", "Electricity"),
        (75.25, "Transport", "2026-02-10", "Bus pass"),
    ])
    login(client)
    response = client.get("/profile")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    tbody = re.search(r"<tbody>(.*?)</tbody>", html, re.S).group(1)

    positions = [tbody.index(d) for d in ("Electricity", "Bus pass", "Groceries")]
    assert positions == sorted(positions)

    assert 'class="badge badge-bills"' in tbody
    assert 'class="badge badge-transport"' in tbody
    assert 'class="badge badge-food"' in tbody
    assert "₹3,000.00" in tbody
    assert "₹75.25" in tbody
    assert "₹1,250.50" in tbody
    assert "No expenses yet." not in html


def test_profile_empty_state(client):
    make_user()
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert "No expenses yet." in html


def test_profile_excludes_other_users_rows(client):
    make_user()
    make_user("Bob", "bob@example.com")
    add_expenses(user_id_for("bob@example.com"),
                 [(500.0, "Shopping", "2026-04-01", "Bob secret purchase")])
    add_expenses(user_id_for("alice@example.com"),
                 [(20.0, "Food", "2026-04-02", "Alice coffee")])
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert "Alice coffee" in html
    assert "Bob secret purchase" not in html

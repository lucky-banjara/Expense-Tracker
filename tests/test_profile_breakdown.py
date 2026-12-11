import sqlite3

import database.db as db

SEED_AMOUNTS = [
    (770.50, "Food"),
    (120.00, "Transport"),
    (1850.00, "Bills"),
    (600.00, "Health"),
    (350.00, "Entertainment"),
    (2200.00, "Shopping"),
    (250.00, "Other"),
]


def make_user(email="alice@example.com", password="secret123"):
    return db.create_user("Alice Smith", email, password)


def add_expenses(user_id, items):
    conn = sqlite3.connect(db.DB_PATH)
    try:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description)"
            " VALUES (?, ?, ?, ?, ?)",
            [
                (user_id, amount, category, "2026-12-01", "test")
                for amount, category in items
            ],
        )
        conn.commit()
    finally:
        conn.close()


def login(client, email="alice@example.com", password="secret123"):
    return client.post("/login", data={"email": email, "password": password})


def test_breakdown_ordered_by_amount_desc_with_name_tiebreak(client):
    user_id = make_user()
    add_expenses(
        user_id,
        [(50, "Food"), (50, "Bills"), (200, "Shopping"), (25, "Food")],
    )
    names = [c["name"] for c in db.get_category_breakdown(user_id)]
    assert names == ["Shopping", "Food", "Bills"]

    user_2 = make_user("tie@example.com")
    add_expenses(user_2, [(10, "Transport"), (10, "Bills"), (10, "Health")])
    names = [c["name"] for c in db.get_category_breakdown(user_2)]
    assert names == ["Bills", "Health", "Transport"]


def test_pcts_are_ints_summing_to_100(client):
    user_id = make_user()
    add_expenses(user_id, [(12.34, "Food"), (56.78, "Bills"), (9.1, "Other")])
    result = db.get_category_breakdown(user_id)
    assert all(isinstance(c["pct"], int) for c in result)
    assert sum(c["pct"] for c in result) == 100


def test_seed_data_rounding_101_corrected_to_100(client):
    user_id = make_user()
    add_expenses(user_id, SEED_AMOUNTS)
    result = db.get_category_breakdown(user_id)
    assert [(c["name"], c["pct"]) for c in result] == [
        ("Shopping", 35),
        ("Bills", 30),
        ("Food", 13),
        ("Health", 10),
        ("Entertainment", 6),
        ("Other", 4),
        ("Transport", 2),
    ]
    assert result[0]["amount"] == 2200.0
    assert result[2]["amount"] == 770.5


def test_rounding_99_corrected_to_100(client):
    user_id = make_user()
    add_expenses(user_id, [(100, "Bills"), (100, "Food"), (100, "Health")])
    result = db.get_category_breakdown(user_id)
    assert [(c["name"], c["pct"]) for c in result] == [
        ("Bills", 34),
        ("Food", 33),
        ("Health", 33),
    ]


def test_single_category_is_100(client):
    user_id = make_user()
    add_expenses(user_id, [(10, "Food"), (5.5, "Food")])
    assert db.get_category_breakdown(user_id) == [
        {"name": "Food", "amount": 15.5, "pct": 100}
    ]


def test_empty_for_user_without_expenses(client):
    user_id = make_user()
    assert db.get_category_breakdown(user_id) == []


def test_other_users_excluded(client):
    alice = make_user()
    bob = make_user("bob@example.com")
    add_expenses(alice, [(100, "Food")])
    add_expenses(bob, [(999, "Shopping"), (50, "Food")])
    assert db.get_category_breakdown(alice) == [
        {"name": "Food", "amount": 100.0, "pct": 100}
    ]


def test_dict_keys_and_types(client):
    user_id = make_user()
    add_expenses(user_id, [(10.005, "Food"), (20, "Bills")])
    for item in db.get_category_breakdown(user_id):
        assert set(item) == {"name", "amount", "pct"}
        assert isinstance(item["amount"], float)
        assert item["amount"] == round(item["amount"], 2)


def test_profile_route_renders_breakdown_rows(client):
    user_id = make_user()
    add_expenses(user_id, SEED_AMOUNTS)
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert html.count('class="pf-breakdown-row"') == 7
    assert "₹2,200.00" in html
    assert "₹770.50" in html
    assert "35%" in html
    assert 'class="pf-bar pf-bar-shopping"' in html
    assert 'value="35"' in html
    assert "No expenses yet." not in html


def test_profile_route_empty_breakdown(client):
    make_user()
    login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert "pf-breakdown-row" not in html
    assert "No expenses yet." in html

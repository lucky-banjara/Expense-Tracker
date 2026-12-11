import re
import sqlite3

import database.db as db


def set_created_at(user_id, created_at):
    conn = sqlite3.connect(db.DB_PATH)
    try:
        with conn:
            conn.execute(
                "UPDATE users SET created_at = ? WHERE id = ?",
                (created_at, user_id),
            )
    finally:
        conn.close()


# ------------------------------------------------------------------ #
# get_user_profile                                                    #
# ------------------------------------------------------------------ #

def test_user_profile_valid_user(client):
    user_id = db.create_user("Asha Verma", "asha@example.com", "password1")
    profile = db.get_user_profile(user_id)
    assert profile["name"] == "Asha Verma"
    assert profile["email"] == "asha@example.com"
    assert set(profile) == {"name", "email", "member_since", "initials"}


def test_user_profile_missing_user_returns_none(client):
    assert db.get_user_profile(999) is None


def test_user_profile_member_since_format(client):
    user_id = db.create_user("Asha Verma", "asha@example.com", "password1")
    set_created_at(user_id, "2026-01-15 09:30:00")
    assert db.get_user_profile(user_id)["member_since"] == "January 2026"


def test_user_profile_member_since_is_month_year(client):
    user_id = db.create_user("Asha Verma", "asha@example.com", "password1")
    member_since = db.get_user_profile(user_id)["member_since"]
    assert re.fullmatch(r"[A-Z][a-z]+ \d{4}", member_since)


def test_user_profile_initials(client):
    two = db.create_user("asha rani verma", "a@example.com", "password1")
    one = db.create_user("Cher", "c@example.com", "password1")
    assert db.get_user_profile(two)["initials"] == "AR"
    assert db.get_user_profile(one)["initials"] == "C"


# ------------------------------------------------------------------ #
# /profile route                                                      #
# ------------------------------------------------------------------ #

def test_profile_logged_out_redirects_to_login(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_shows_real_user_not_placeholder(client):
    db.create_user("Asha Verma", "asha@example.com", "password1")
    client.post(
        "/login", data={"email": "asha@example.com", "password": "password1"}
    )
    body = client.get("/profile").data.decode()
    assert "Asha Verma" in body
    assert "asha@example.com" in body
    assert "demo@spendly.com" not in body
    assert 'class="pf-avatar" aria-hidden="true">AV<' in body


def test_profile_seed_user_end_to_end(client):
    """The seeded demo account shows its real data on /profile."""
    db.seed_db()
    client.post(
        "/login", data={"email": "demo@spendly.com", "password": "demo123"}
    )
    body = client.get("/profile").data.decode()

    assert "Demo User" in body
    assert "demo@spendly.com" in body
    assert "₹6,140.50" in body
    assert re.search(r'pf-stat-value">\s*8\s*<', body)
    assert re.search(r'pf-stat-value">\s*Shopping\s*<', body)

    tbody = body.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    dates = re.findall(r'class="pf-date">([\d-]+)<', tbody)
    assert len(dates) == 8
    assert dates == sorted(dates, reverse=True)
    assert dates[0].endswith("-26") and dates[-1].endswith("-01")

    assert body.count('class="pf-breakdown-row"') == 7
    percents = [int(p) for p in re.findall(r'pf-breakdown-percent">(\d+)%<', body)]
    assert percents == [35, 30, 13, 10, 6, 4, 2]
    assert sum(percents) == 100

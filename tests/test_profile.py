import re
from pathlib import Path

import database.db as db

EMAIL = "demo@spendly.com"
PASSWORD = "demo123"
TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "profile.html"


def log_in(client):
    user_id = db.create_user("Demo User", EMAIL, PASSWORD)
    client.post("/login", data={"email": EMAIL, "password": PASSWORD})
    return user_id


def test_profile_redirects_when_logged_out(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_profile_renders_when_logged_in(client):
    log_in(client)
    resp = client.get("/profile")
    assert resp.status_code == 200


def test_profile_stale_session_redirects_and_clears(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 999
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_lands_on_profile(client):
    log_in(client)
    resp = client.post(
        "/login", data={"email": EMAIL, "password": PASSWORD}, follow_redirects=True
    )
    assert resp.request.path == "/profile"


def test_profile_user_card(client):
    log_in(client)
    body = client.get("/profile").data.decode()
    assert "Demo User" in body
    assert EMAIL in body
    assert "Member since" in body


def test_profile_summary_stats(client):
    log_in(client)
    body = client.get("/profile").data.decode()
    assert "₹7,630.00" in body
    assert "Total spent" in body
    assert "Transactions" in body
    assert "Top category" in body
    assert re.search(r'pf-stat-value">\s*7\s*<', body)
    assert re.search(r'pf-stat-value">\s*Food\s*<', body)


def test_profile_transactions_table(client):
    log_in(client)
    body = client.get("/profile").data.decode()
    tbody = body.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert tbody.count("<tr>") >= 3
    assert "badge badge-food" in tbody


def test_profile_category_breakdown(client):
    log_in(client)
    body = client.get("/profile").data.decode()
    assert body.count('class="pf-breakdown-row"') >= 3
    assert "<progress" in body


def test_breakdown_sums_to_total(app_module):
    stats, breakdown = app_module._summarise(app_module.PROFILE_TRANSACTIONS)
    assert sum(c["total"] for c in breakdown) == stats["total"]
    assert abs(sum(c["percent"] for c in breakdown) - 100) <= len(breakdown)


def test_navbar_logged_in(client):
    log_in(client)
    body = client.get("/profile").data.decode()
    assert 'class="nav-user">Demo User<' in body
    assert 'href="/profile"' in body
    assert "Sign out" in body
    assert "Get started" not in body


def test_navbar_logged_out(client):
    body = client.get("/").data.decode()
    assert 'href="/profile"' not in body
    assert "Sign out" not in body


def test_template_has_no_hex_or_inline_styles():
    source = TEMPLATE.read_text()
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", source)
    assert "style=" not in source
    assert "<style" not in source


def test_profile_css_has_no_hex():
    css = (TEMPLATE.parent.parent / "static" / "css" / "profile.css").read_text()
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", css)

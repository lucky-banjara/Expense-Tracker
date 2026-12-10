import database.db as db

EMAIL = "demo@spendly.com"
PASSWORD = "demo123"
ERROR = b"Invalid email or password."


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password})


def make_user():
    return db.create_user("Demo User", EMAIL, PASSWORD)


def session_user_id(client):
    with client.session_transaction() as sess:
        return sess.get("user_id")


def test_get_login_renders_form(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    assert b'name="email"' in resp.data


def test_login_success_redirects_to_profile(client):
    user_id = make_user()
    resp = login(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert "session=" in resp.headers.get("Set-Cookie", "")
    assert session_user_id(client) == user_id


def test_login_email_case_and_whitespace_insensitive(client):
    user_id = make_user()
    resp = login(client, email="  Demo@Spendly.com ")
    assert resp.status_code == 302
    assert session_user_id(client) == user_id


def test_login_wrong_password(client):
    make_user()
    resp = login(client, password="wrong-password")
    assert resp.status_code == 400
    assert ERROR in resp.data
    assert session_user_id(client) is None


def test_login_unknown_email_same_error(client):
    make_user()
    wrong_pw = login(client, password="wrong-password")
    unknown = login(client, email="nobody@example.com")
    assert unknown.status_code == wrong_pw.status_code == 400
    assert ERROR in unknown.data
    assert session_user_id(client) is None


def test_empty_fields_rejected(client):
    make_user()
    resp = login(client, email="", password="")
    assert resp.status_code == 400
    assert session_user_id(client) is None


def test_failed_login_keeps_email_not_password(client):
    make_user()
    resp = login(client, password="secret-wrong-pw")
    body = resp.data.decode()
    assert f'value="{EMAIL}"' in body
    assert "secret-wrong-pw" not in body


def test_login_page_redirects_when_logged_in(client):
    make_user()
    login(client)
    resp = client.get("/login")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_logout_clears_session(client):
    make_user()
    login(client)
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    assert session_user_id(client) is None
    assert client.get("/login").status_code == 200


def test_logout_when_logged_out(client):
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_navbar_logged_out(client):
    body = client.get("/").data
    assert b"Sign in" in body
    assert b"Get started" in body
    assert b"Sign out" not in body


def test_navbar_logged_in(client):
    make_user()
    login(client)
    body = client.get("/").data
    assert b"Sign out" in body
    assert b"Get started" not in body


def test_stale_session_treated_as_logged_out(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 9999
    assert b"Sign out" not in client.get("/").data
    assert client.get("/login").status_code == 200


def test_register_then_login(client):
    client.post(
        "/register",
        data={
            "name": "Asha Rao",
            "email": "asha@example.com",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    resp = login(client, "asha@example.com", "password123")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_register_page_redirects_when_logged_in(client):
    make_user()
    login(client)
    resp = client.get("/register")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_register_post_blocked_when_logged_in(client, user_rows):
    make_user()
    login(client)
    resp = client.post(
        "/register",
        data={
            "name": "Other",
            "email": "other@example.com",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert user_rows("other@example.com") == []

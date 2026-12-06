import pytest
from werkzeug.security import check_password_hash

import database.db as db

VALID = {"name": "Asha Rao", "email": "asha@example.com", "password": "password123"}


def post(client, **overrides):
    data = {**VALID, **overrides}
    data.setdefault("confirm_password", data["password"])
    return client.post("/register", data=data)


def test_get_register_renders_form(client):
    resp = client.get("/register")
    assert resp.status_code == 200
    assert b'name="email"' in resp.data


def test_valid_registration_redirects_to_login(client, user_rows):
    resp = post(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    assert len(user_rows()) == 1


def test_password_is_hashed(client, user_rows):
    post(client)
    stored = user_rows(VALID["email"])[0]["password_hash"]
    assert stored != VALID["password"]
    assert check_password_hash(stored, VALID["password"])


def test_duplicate_email_rejected(client, user_rows):
    post(client)
    resp = post(client)
    assert resp.status_code == 400
    assert b"already exists" in resp.data
    assert len(user_rows()) == 1


def test_duplicate_email_case_insensitive(client, user_rows):
    post(client)
    resp = post(client, email="ASHA@Example.com")
    assert resp.status_code == 400
    assert len(user_rows()) == 1


def test_short_password_rejected(client, user_rows):
    resp = post(client, password="short12")
    assert resp.status_code == 400
    assert b"at least 8 characters" in resp.data
    assert user_rows() == []


def test_eight_character_password_accepted(client):
    assert post(client, password="12345678").status_code == 302


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"name": "   "},
        {"email": ""},
        {"email": "foo"},
        {"email": "@x.com"},
        {"email": "a@"},
    ],
)
def test_invalid_fields_rejected(client, user_rows, overrides):
    resp = post(client, **overrides)
    assert resp.status_code == 400
    assert user_rows() == []


def test_failed_submit_repopulates_fields(client):
    resp = post(client, password="short")
    body = resp.data.decode()
    assert 'value="Asha Rao"' in body
    assert 'value="asha@example.com"' in body
    assert "short" not in body.replace("Password must be at least", "")


def test_form_action_matches_url_for(client, app_module):
    with app_module.app.test_request_context():
        from flask import url_for

        expected = f'action="{url_for("register")}"'
    assert expected in client.get("/register").data.decode()


def test_integrity_error_returns_400(client, app_module, monkeypatch, user_rows):
    db.create_user("Existing", VALID["email"], "password123")
    monkeypatch.setattr(app_module, "get_user_by_email", lambda email: None)
    resp = post(client)
    assert resp.status_code == 400
    assert b"already exists" in resp.data
    assert len(user_rows()) == 1


def test_email_normalised(client, user_rows):
    post(client, email="  A@B.com ")
    assert len(user_rows("a@b.com")) == 1


def test_password_mismatch_rejected(client, user_rows):
    resp = post(client, confirm_password="different123")
    assert resp.status_code == 400
    assert b"Passwords do not match." in resp.data
    assert user_rows() == []


def test_missing_confirm_password_rejected(client, user_rows):
    resp = client.post("/register", data=VALID)
    assert resp.status_code == 400
    assert user_rows() == []


def test_form_has_confirm_password_field(client):
    assert b'name="confirm_password"' in client.get("/register").data

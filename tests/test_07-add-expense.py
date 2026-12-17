"""Spec tests for Step 7: Add Expense (.claude/specs/07-add-expense.md).

Every test that touches the database depends on the `client` fixture from
conftest.py, which points database.db at a throwaway file. app.py is never
imported here.
"""

import sqlite3
from datetime import date, timedelta
from html.parser import HTMLParser

import pytest

import database.db as db

ADD_URL = "/expenses/add"
PASSWORD = "test-password-123"
SPEC_CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "source", "track", "wbr"}


# ------------------------------------------------------------------ #
# Helpers                                                             #
# ------------------------------------------------------------------ #

class _Page(HTMLParser):
    """Collect every element with its attributes and text content."""

    def __init__(self, response):
        super().__init__()
        self.elements = []
        self._open = []
        self.feed(response.get_data(as_text=True))
        self.close()

    def handle_starttag(self, tag, attrs):
        element = {
            "tag": tag,
            "attrs": {key: value or "" for key, value in attrs},
            "text": "",
            "parent": self._open[-1] if self._open else None,
        }
        self.elements.append(element)
        if tag not in VOID_TAGS:
            self._open.append(element)

    def handle_endtag(self, tag):
        for index in range(len(self._open) - 1, -1, -1):
            if self._open[index]["tag"] == tag:
                del self._open[index:]
                return

    def handle_data(self, data):
        for element in self._open:
            element["text"] += data

    def all(self, tag):
        return [e for e in self.elements if e["tag"] == tag]

    def field(self, name):
        matches = [
            e for e in self.elements
            if e["tag"] in ("input", "select", "textarea")
            and e["attrs"].get("name") == name
        ]
        assert len(matches) == 1, f"Expected exactly one '{name}' field"
        return matches[0]

    def value(self, name):
        """The value a browser would show in the named field."""
        field = self.field(name)
        if field["tag"] == "input":
            return field["attrs"].get("value", "")
        if field["tag"] == "textarea":
            return field["text"]
        selected = [
            o for o in self.all("option")
            if o["parent"] is field and "selected" in o["attrs"]
        ]
        return selected[0]["attrs"].get("value", "") if selected else ""

    def error_text(self):
        return " ".join(
            e["text"].strip() for e in self.elements
            if "error" in e["attrs"].get("class", "")
        ).strip()

    def rows(self):
        """Table body rows as lists of stripped cell text."""
        rows = []
        for tr in self.all("tr"):
            cells = [
                " ".join(td["text"].split())
                for td in self.all("td") if td["parent"] is tr
            ]
            if cells:
                rows.append(cells)
        return rows


def _make_user(email="alice@example.com", name="Alice Tester"):
    return db.create_user(name, email, PASSWORD)


def _login(client, email="alice@example.com"):
    response = client.post("/login", data={"email": email, "password": PASSWORD})
    assert response.status_code == 302, "Test setup: login should succeed"


def _expenses():
    """All expense rows in the current test database, oldest id first."""
    conn = db.get_db()
    try:
        return conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()
    finally:
        conn.close()


def _form(**overrides):
    data = {
        "amount": "250.75",
        "category": "Food",
        "date": date.today().isoformat(),
        "description": "Lunch with team",
    }
    data.update(overrides)
    return data


def _assert_saved_redirect(response):
    assert response.status_code == 302, "Valid input should redirect"
    assert response.headers["Location"].endswith("/profile"), (
        "Valid input should redirect to the profile page"
    )


def _assert_rejected(response):
    assert response.status_code == 400, "Invalid input should return 400"
    page = _Page(response)
    assert page.error_text(), "Expected an error message on the form"
    assert page.field("amount"), "Expected the form to be re-rendered"
    assert _expenses() == [], "Invalid input must not write anything"


@pytest.fixture
def user_id(client):
    return _make_user()


@pytest.fixture
def auth_client(client, user_id):
    _login(client)
    return client


# ------------------------------------------------------------------ #
# Data layer                                                          #
# ------------------------------------------------------------------ #

class TestDataLayer:
    def test_categories_is_the_fixed_tuple(self):
        assert isinstance(db.CATEGORIES, tuple), "CATEGORIES should be a tuple"
        assert db.CATEGORIES == SPEC_CATEGORIES

    def test_create_expense_inserts_one_row_and_returns_its_id(self, user_id):
        new_id = db.create_expense(
            user_id, 99.5, "Bills", "2026-03-04", "Water bill"
        )

        rows = _expenses()
        assert len(rows) == 1, "Expected exactly one row"
        row = rows[0]
        assert row["id"] == new_id, "Should return the new row's id"
        assert (
            row["user_id"], row["amount"], row["category"],
            row["date"], row["description"],
        ) == (user_id, 99.5, "Bills", "2026-03-04", "Water bill")

    def test_create_expense_with_none_description_stores_null(self, user_id):
        db.create_expense(user_id, 10.0, "Other", "2026-03-04", None)

        assert _expenses()[0]["description"] is None

    def test_create_expense_for_unknown_user_raises_and_saves_nothing(
        self, client
    ):
        with pytest.raises(sqlite3.IntegrityError):
            db.create_expense(9999, 10.0, "Food", "2026-03-04", None)

        assert _expenses() == []


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    def test_get_logged_out_redirects_to_login(self, client):
        response = client.get(ADD_URL)

        assert response.status_code == 302
        assert response.headers["Location"].endswith("/login")

    @pytest.mark.parametrize("amount", ["250.75", "not-a-number"])
    def test_post_logged_out_redirects_and_writes_nothing(
        self, client, user_id, amount
    ):
        response = client.post(
            ADD_URL, data=_form(amount=amount, user_id=str(user_id))
        )

        assert response.status_code == 302, "Guard applies before validation"
        assert response.headers["Location"].endswith("/login")
        assert _expenses() == []

    @pytest.mark.parametrize("method", ["get", "post"])
    def test_session_for_nonexistent_user_redirects_to_login(
        self, client, method
    ):
        with client.session_transaction() as session:
            session["user_id"] = 9999

        response = getattr(client, method)(ADD_URL)

        assert response.status_code == 302
        assert response.headers["Location"].endswith("/login")
        assert _expenses() == []

    def test_after_logout_post_writes_nothing(self, auth_client):
        auth_client.get("/logout")

        response = auth_client.post(ADD_URL, data=_form())

        assert response.status_code == 302
        assert response.headers["Location"].endswith("/login")
        assert _expenses() == []


# ------------------------------------------------------------------ #
# The empty form                                                      #
# ------------------------------------------------------------------ #

class TestForm:
    def test_get_renders_form_posting_to_add_expense(self, auth_client):
        response = auth_client.get(ADD_URL)

        assert response.status_code == 200
        forms = [
            f for f in _Page(response).all("form")
            if f["attrs"].get("action") == ADD_URL
        ]
        assert len(forms) == 1, "Expected a form targeting add_expense"
        assert forms[0]["attrs"].get("method", "").lower() == "post"

    def test_get_prefills_today_and_leaves_other_fields_empty(
        self, auth_client
    ):
        before = date.today().isoformat()
        page = _Page(auth_client.get(ADD_URL))
        after = date.today().isoformat()

        assert page.value("date") in (before, after), "Date should be today"
        assert page.value("amount") == ""
        assert page.value("category") == ""
        assert page.value("description") == ""

    def test_get_field_attributes_match_spec(self, auth_client):
        page = _Page(auth_client.get(ADD_URL))

        amount = page.field("amount")["attrs"]
        assert amount.get("type") == "number"
        assert amount.get("step") == "0.01"
        assert amount.get("min") == "0.01"
        assert "required" in amount

        assert page.field("category")["tag"] == "select"
        assert "required" in page.field("category")["attrs"]

        expense_date = page.field("date")["attrs"]
        assert expense_date.get("type") == "date"
        assert "required" in expense_date

        description = page.field("description")["attrs"]
        assert description.get("maxlength") == "200"
        assert "required" not in description, "Description is optional"

    def test_get_category_options_are_placeholder_plus_categories(
        self, auth_client
    ):
        page = _Page(auth_client.get(ADD_URL))

        values = [o["attrs"].get("value") for o in page.all("option")]
        assert values == ["", *SPEC_CATEGORIES]

    def test_get_has_rupee_label_submit_button_and_cancel_link(
        self, auth_client
    ):
        page = _Page(auth_client.get(ADD_URL))

        assert any("₹" in label["text"] for label in page.all("label")), (
            "Amount should be labelled with the rupee sign"
        )
        assert any(
            b["text"].strip() == "Add expense"
            and b["attrs"].get("type", "submit") == "submit"
            for b in page.all("button")
        ) or any(
            i["attrs"].get("type") == "submit"
            and i["attrs"].get("value") == "Add expense"
            for i in page.all("input")
        ), "Expected an 'Add expense' submit button"
        assert any(
            a["text"].strip() == "Cancel" and a["attrs"].get("href") == "/profile"
            for a in page.all("a")
        ), "Expected a Cancel link to the profile page"

    def test_get_writes_nothing(self, auth_client):
        auth_client.get(ADD_URL)

        assert _expenses() == []

    def test_profile_links_to_the_form(self, auth_client):
        page = _Page(auth_client.get("/profile"))

        assert any(a["attrs"].get("href") == ADD_URL for a in page.all("a"))


# ------------------------------------------------------------------ #
# Valid submissions                                                   #
# ------------------------------------------------------------------ #

class TestValidSubmission:
    def test_post_saves_row_for_session_user_and_redirects(
        self, auth_client, user_id
    ):
        data = _form()

        response = auth_client.post(ADD_URL, data=data)

        _assert_saved_redirect(response)
        rows = _expenses()
        assert len(rows) == 1
        assert rows[0]["user_id"] == user_id
        assert rows[0]["amount"] == pytest.approx(250.75)
        assert rows[0]["category"] == "Food"
        assert rows[0]["date"] == data["date"]
        assert rows[0]["description"] == "Lunch with team"

    def test_post_ignores_user_id_from_the_form(self, auth_client, user_id):
        other_id = _make_user("bob@example.com", "Bob Other")

        response = auth_client.post(ADD_URL, data=_form(user_id=str(other_id)))

        _assert_saved_redirect(response)
        assert [r["user_id"] for r in _expenses()] == [user_id]

    @pytest.mark.parametrize(
        "amount, stored",
        [
            ("0.01", 0.01),
            ("1", 1.0),
            ("12.5", 12.5),
            ("12.50", 12.5),
            ("9999999.99", 9999999.99),
            ("10000000", 10_000_000.0),
        ],
    )
    def test_post_accepts_amount_within_limits(
        self, auth_client, amount, stored
    ):
        response = auth_client.post(ADD_URL, data=_form(amount=amount))

        _assert_saved_redirect(response)
        assert _expenses()[0]["amount"] == pytest.approx(stored)

    @pytest.mark.parametrize("category", SPEC_CATEGORIES)
    def test_post_accepts_every_category(self, auth_client, category):
        response = auth_client.post(ADD_URL, data=_form(category=category))

        _assert_saved_redirect(response)
        assert _expenses()[0]["category"] == category

    @pytest.mark.parametrize(
        "expense_date",
        [
            "2000-01-01",
            "2024-02-29",
            (date.today() + timedelta(days=400)).isoformat(),
        ],
    )
    def test_post_accepts_past_leap_day_and_future_dates(
        self, auth_client, expense_date
    ):
        response = auth_client.post(ADD_URL, data=_form(date=expense_date))

        _assert_saved_redirect(response)
        assert _expenses()[0]["date"] == expense_date

    @pytest.mark.parametrize("description", ["", "   \t  "])
    def test_post_blank_description_is_stored_as_null(
        self, auth_client, description
    ):
        response = auth_client.post(
            ADD_URL, data=_form(description=description)
        )

        _assert_saved_redirect(response)
        assert _expenses()[0]["description"] is None

    def test_post_without_description_field_is_stored_as_null(
        self, auth_client
    ):
        data = _form()
        del data["description"]

        response = auth_client.post(ADD_URL, data=data)

        _assert_saved_redirect(response)
        assert _expenses()[0]["description"] is None

    def test_post_trims_whitespace_before_validating_and_saving(
        self, auth_client
    ):
        response = auth_client.post(
            ADD_URL,
            data=_form(
                amount="  42.10  ",
                category=" Health ",
                date=" 2026-03-04 ",
                description="  Pharmacy  ",
            ),
        )

        _assert_saved_redirect(response)
        row = _expenses()[0]
        assert row["amount"] == pytest.approx(42.10)
        assert row["category"] == "Health"
        assert row["date"] == "2026-03-04"
        assert row["description"] == "Pharmacy"

    @pytest.mark.parametrize("description", ["x" * 200, "  " + "x" * 200 + "  "])
    def test_post_accepts_200_character_description(
        self, auth_client, description
    ):
        response = auth_client.post(
            ADD_URL, data=_form(description=description)
        )

        _assert_saved_redirect(response)
        assert _expenses()[0]["description"] == "x" * 200

    def test_post_stores_sql_injection_text_literally(self, auth_client):
        payload = "'); DROP TABLE expenses; --"

        response = auth_client.post(ADD_URL, data=_form(description=payload))

        _assert_saved_redirect(response)
        assert [r["description"] for r in _expenses()] == [payload]

    def test_post_same_expense_twice_saves_two_rows(self, auth_client):
        auth_client.post(ADD_URL, data=_form())
        auth_client.post(ADD_URL, data=_form())

        assert len(_expenses()) == 2


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

class TestValidation:
    @pytest.mark.parametrize(
        "amount",
        [
            "", "   ", "0", "0.00", "-5", "-0.01", "abc", "12abc", "1,000",
            "nan", "NaN", "inf", "Infinity", "-inf", "1e999", "1e-3",
            "12.345", "0.001", "10000000.01", "10000001",
        ],
    )
    def test_post_invalid_amount_is_rejected(self, auth_client, amount):
        _assert_rejected(auth_client.post(ADD_URL, data=_form(amount=amount)))

    @pytest.mark.parametrize(
        "category",
        ["", "Travel", "food", "FOOD", "Food,Bills", "Food' OR '1'='1"],
    )
    def test_post_unknown_category_is_rejected(self, auth_client, category):
        _assert_rejected(
            auth_client.post(ADD_URL, data=_form(category=category))
        )

    @pytest.mark.parametrize(
        "expense_date",
        [
            "", "   ", "today", "2026-02-30", "2025-02-29", "2026-13-01",
            "2026-00-10", "20260101", "2026-1-5", "05/01/2026", "01-05-2026",
            "2026-01-01T10:00", "2026-W01-1",
        ],
    )
    def test_post_invalid_date_is_rejected(self, auth_client, expense_date):
        _assert_rejected(
            auth_client.post(ADD_URL, data=_form(date=expense_date))
        )

    def test_post_201_character_description_is_rejected(self, auth_client):
        _assert_rejected(
            auth_client.post(ADD_URL, data=_form(description="x" * 201))
        )

    @pytest.mark.parametrize("missing", ["amount", "category", "date"])
    def test_post_missing_required_field_is_rejected(
        self, auth_client, missing
    ):
        data = _form()
        del data[missing]

        _assert_rejected(auth_client.post(ADD_URL, data=data))

    def test_post_empty_body_is_rejected(self, auth_client):
        _assert_rejected(auth_client.post(ADD_URL, data={}))

    @pytest.mark.parametrize(
        "bad",
        [
            {"amount": "-5"},
            {"date": "2026-02-30"},
            {"description": "y" * 201},
        ],
    )
    def test_post_error_keeps_submitted_values(self, auth_client, bad):
        data = _form(
            amount="77.25",
            category="Transport",
            date="2026-03-04",
            description="Cab home",
        )
        data.update(bad)

        response = auth_client.post(ADD_URL, data=data)

        assert response.status_code == 400
        page = _Page(response)
        for name, submitted in data.items():
            assert page.value(name) == submitted, f"'{name}' was not kept"

    def test_post_error_with_unknown_category_keeps_other_values(
        self, auth_client
    ):
        response = auth_client.post(
            ADD_URL,
            data=_form(category="Travel", date="2026-03-04"),
        )

        assert response.status_code == 400
        page = _Page(response)
        assert page.value("amount") == "250.75"
        assert page.value("date") == "2026-03-04"
        assert page.value("description") == "Lunch with team"

    def test_post_error_escapes_redisplayed_input(self, auth_client):
        payload = '"><script>alert(1)</script>'

        response = auth_client.post(
            ADD_URL, data=_form(amount="0", description=payload)
        )

        assert response.status_code == 400
        assert b"<script>alert(1)</script>" not in response.data
        assert _Page(response).value("description") == payload


# ------------------------------------------------------------------ #
# The profile page after adding                                       #
# ------------------------------------------------------------------ #

class TestProfileIntegration:
    def test_profile_totals_count_and_breakdown_include_new_expense(
        self, auth_client, user_id
    ):
        db.create_expense(
            user_id, 1000.0, "Bills", date.today().isoformat(), "Rent share"
        )

        response = auth_client.post(
            ADD_URL,
            data=_form(amount="234.50", category="Health"),
            follow_redirects=True,
        )

        assert response.status_code == 200
        assert response.request.path == "/profile"
        html = response.get_data(as_text=True)
        assert "₹1,234.50" in html, "Total should include the new expense"
        assert "₹234.50" in html, "New amount should be shown"
        assert len(_Page(response).rows()) == 2, "Both transactions listed"
        assert db.get_summary_stats(user_id)["transaction_count"] == 2
        breakdown = {
            item["name"]: item["amount"]
            for item in db.get_category_breakdown(user_id)
        }
        assert breakdown == {"Bills": 1000.0, "Health": 234.5}

    @pytest.mark.parametrize("days_ahead", [0, 30])
    def test_expense_dated_today_or_later_is_in_recent_transactions(
        self, auth_client, user_id, days_ahead
    ):
        # Ten older rows fill the list, so the new one must displace one.
        for _ in range(10):
            db.create_expense(user_id, 1.0, "Other", "2000-01-01", "Old item")
        expense_date = (date.today() + timedelta(days=days_ahead)).isoformat()

        auth_client.post(
            ADD_URL,
            data=_form(date=expense_date, description="Brand new item"),
        )
        rows = _Page(auth_client.get("/profile")).rows()

        assert any("Brand new item" in cells for cells in rows)

    def test_expense_without_description_shows_dash(self, auth_client):
        response = auth_client.post(
            ADD_URL, data=_form(description=""), follow_redirects=True
        )

        rows = _Page(response).rows()
        assert len(rows) == 1
        assert "—" in rows[0], "Empty description should show a dash"
        assert "None" not in rows[0]

    def test_new_expense_is_not_visible_to_another_user(
        self, app_module, auth_client
    ):
        bob_id = _make_user("bob@example.com", "Bob Other")
        bob = app_module.app.test_client()
        _login(bob, "bob@example.com")

        auth_client.post(
            ADD_URL,
            data=_form(amount="4321.00", description="Alice secret purchase"),
        )
        response = bob.get("/profile")

        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert "Alice secret purchase" not in html
        assert "4,321.00" not in html
        assert db.get_summary_stats(bob_id)["transaction_count"] == 0

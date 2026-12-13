"""Spec tests for Step 6: date filter on the profile page.

Based on .claude/specs/06-date-filter-profile.md.

app.py is never imported here: the app_module and client fixtures in
conftest.py import it against a throwaway database.
"""

import re
import sqlite3
from datetime import date
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import pytest

import database.db as db

# The spec's "seed month" is March 2025 throughout these tests.
TODAY = date(2025, 3, 15)

EMPTY_RANGE = "No expenses in this date range."
EMPTY_EVER = "No expenses yet."
PRESET_LABELS = ("This month", "Last 3 months", "Last 6 months")

SEED_DESCRIPTIONS = [
    "Dinner out",
    "Gift wrapping",
    "New shoes",
    "Movie tickets",
    "Pharmacy",
    "Electricity bill",
    "Metro card top-up",
    "Groceries",
]


# ------------------------------------------------------------------ #
# HTML helpers                                                        #
# ------------------------------------------------------------------ #

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "source", "track", "wbr"}


class Node:
    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.parent = parent
        self.children = []

    @property
    def classes(self):
        return (self.attrs.get("class") or "").split()

    @property
    def text(self):
        raw = "".join(
            c if isinstance(c, str) else f" {c.text} " for c in self.children
        )
        return " ".join(raw.split())

    def find_all(self, tag=None, cls=None):
        found = []
        for child in self.children:
            if isinstance(child, str):
                continue
            if (tag is None or child.tag == tag) and (
                cls is None or cls in child.classes
            ):
                found.append(child)
            found.extend(child.find_all(tag, cls))
        return found


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.current = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.current)
        self.current.children.append(node)
        if tag not in VOID_TAGS:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(Node(tag, dict(attrs), self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node is not self.root:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent

    def handle_data(self, data):
        self.current.children.append(data)


class Page:
    def __init__(self, response):
        self.status = response.status_code
        self.html = response.get_data(as_text=True)
        builder = TreeBuilder()
        builder.feed(self.html)
        self.root = builder.root

    @property
    def stats(self):
        """(total spent, transaction count, top category) as displayed."""
        values = self.root.find_all("span", "pf-stat-value")
        assert len(values) == 3, "Expected three summary stat cards"
        return tuple(v.text.replace("₹ ", "₹") for v in values)

    @property
    def transactions(self):
        """(description, category, amount) for each listed transaction."""
        rows = []
        for body in self.root.find_all("tbody"):
            for tr in body.find_all("tr"):
                cells = [td.text for td in tr.find_all("td")]
                rows.append((cells[1], cells[2], cells[3]))
        return rows

    @property
    def descriptions(self):
        return [row[0] for row in self.transactions]

    @property
    def breakdown(self):
        """(category, percent) for each breakdown row, in page order."""
        rows = []
        for li in self.root.find_all("li", "pf-breakdown-row"):
            name = li.find_all(cls="badge")[0].text
            pct = li.find_all(cls="pf-breakdown-percent")[0].text
            rows.append((name, int(pct.rstrip("%"))))
        return rows

    @property
    def errors(self):
        return [
            n.text
            for n in self.root.find_all()
            if (n.attrs.get("role") == "alert" or "auth-error" in n.classes)
            and n.text
        ]

    @property
    def user_card(self):
        return self.root.find_all(cls="pf-user")[0].text

    def input(self, name):
        matches = [
            n for n in self.root.find_all("input")
            if n.attrs.get("name") == name
        ]
        assert len(matches) == 1, f"Expected one input named {name}"
        return matches[0]

    def value(self, name):
        return self.input(name).attrs.get("value") or ""

    def links(self, text):
        return [a for a in self.root.find_all("a") if a.text == text]

    def link(self, text):
        matches = self.links(text)
        assert len(matches) == 1, f"Expected exactly one '{text}' link"
        return matches[0]

    @property
    def highlighted_presets(self):
        def is_highlighted(a):
            current = a.attrs.get("aria-current") not in (None, "false")
            marked = any("active" in c or "selected" in c for c in a.classes)
            return current or marked

        return [
            label for label in PRESET_LABELS if is_highlighted(self.link(label))
        ]


# ------------------------------------------------------------------ #
# Data helpers and fixtures                                           #
# ------------------------------------------------------------------ #

def freeze_today(monkeypatch, module, today):
    """Make module.date.today() return a fixed day."""

    class FrozenDate(date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    monkeypatch.setattr(module, "date", FrozenDate)


def add_expense(user_id, amount, category, day, description):
    conn = db.get_db()
    try:
        with conn:
            conn.execute(
                "INSERT INTO expenses "
                "(user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, amount, category, day, description),
            )
    finally:
        conn.close()


def snapshot():
    """Every row of both tables, for checking that nothing changed."""
    conn = sqlite3.connect(db.DB_PATH)
    try:
        return (
            conn.execute("SELECT * FROM users ORDER BY id").fetchall(),
            conn.execute("SELECT * FROM expenses ORDER BY id").fetchall(),
        )
    finally:
        conn.close()


def log_in(client, email, password):
    response = client.post(
        "/login", data={"email": email, "password": password}
    )
    assert response.status_code == 302, "Login failed during test setup"


def get_profile(client, **params):
    return Page(client.get("/profile", query_string=params))


@pytest.fixture
def seeded(client, app_module, monkeypatch):
    """Logged in as the demo user, with seed data in March 2025."""
    freeze_today(monkeypatch, db, TODAY)
    freeze_today(monkeypatch, app_module, TODAY)
    db.seed_db()
    log_in(client, "demo@spendly.com", "demo123")
    return client


@pytest.fixture
def user_id(client):
    """Id of a logged-in user who has no expenses yet."""
    uid = db.create_user("Test Person", "test@example.com", "password123")
    log_in(client, "test@example.com", "password123")
    return uid


def seed_day(day):
    return TODAY.replace(day=day).isoformat()


def assert_unfiltered_seed(page):
    assert page.stats == ("₹6,140.50", "8", "Shopping")
    assert page.descriptions == SEED_DESCRIPTIONS
    assert sum(pct for _, pct in page.breakdown) == 100
    assert len(page.breakdown) == 7


# ------------------------------------------------------------------ #
# Definition of done: seed figures                                    #
# ------------------------------------------------------------------ #

class TestSeedFigures:
    def test_profile_without_filter_shows_all_time_figures(self, seeded):
        page = get_profile(seeded)
        assert page.status == 200
        assert_unfiltered_seed(page)
        assert not page.errors, "No error expected without a filter"

    def test_filter_day_1_to_10_shows_expected_stats(self, seeded):
        page = get_profile(
            seeded, start_date=seed_day(1), end_date=seed_day(10)
        )
        assert page.status == 200
        assert page.stats == ("₹3,020.00", "4", "Bills")
        assert page.descriptions == [
            "Pharmacy", "Electricity bill", "Metro card top-up", "Groceries"
        ], "Expected only days 1-10, newest first"

    def test_filter_day_1_to_10_shows_expected_breakdown(self, seeded):
        page = get_profile(
            seeded, start_date=seed_day(1), end_date=seed_day(10)
        )
        assert page.breakdown == [
            ("Bills", 61), ("Health", 20), ("Food", 15), ("Transport", 4)
        ]

    def test_filter_single_day_shows_only_that_expense(self, seeded):
        page = get_profile(
            seeded, start_date=seed_day(22), end_date=seed_day(22)
        )
        assert page.status == 200, "start equal to end must be accepted"
        assert page.transactions == [("Gift wrapping", "Other", "₹250.00")]
        assert page.stats == ("₹250.00", "1", "Other")
        assert page.breakdown == [("Other", 100)]

    def test_filter_start_only_has_no_upper_bound(self, seeded):
        page = get_profile(seeded, start_date=seed_day(18))
        assert page.status == 200
        assert page.stats[:2] == ("₹2,770.50", "3")
        assert page.descriptions == [
            "Dinner out", "Gift wrapping", "New shoes"
        ]

    def test_filter_end_only_has_no_lower_bound(self, seeded):
        page = get_profile(seeded, end_date=seed_day(4))
        assert page.status == 200
        assert page.stats[:2] == ("₹570.00", "2")
        assert page.descriptions == ["Metro card top-up", "Groceries"]

    def test_filter_with_no_matches_shows_empty_states(self, seeded):
        page = get_profile(
            seeded, start_date="2020-01-01", end_date="2020-01-31"
        )
        assert page.status == 200
        assert page.stats == ("₹0.00", "0", "—")
        assert page.transactions == []
        assert page.breakdown == []
        assert page.html.count(EMPTY_RANGE) == 2, (
            "Both the list and the breakdown should show the range message"
        )
        assert EMPTY_EVER not in page.html


# ------------------------------------------------------------------ #
# Query parameter behaviour                                           #
# ------------------------------------------------------------------ #

class TestBounds:
    @pytest.mark.parametrize("params", [
        {"start_date": ""},
        {"end_date": ""},
        {"start_date": "", "end_date": ""},
    ])
    def test_empty_values_behave_like_no_filter(self, seeded, params):
        page = get_profile(seeded, **params)
        assert page.status == 200
        assert_unfiltered_seed(page)
        assert not page.errors
        assert not page.links("Clear"), "No filter is active"

    @pytest.mark.parametrize("params, expected", [
        ({"start_date": seed_day(18), "end_date": ""}, "3"),
        ({"start_date": "", "end_date": seed_day(4)}, "2"),
    ])
    def test_one_empty_value_leaves_that_side_open(
        self, seeded, params, expected
    ):
        page = get_profile(seeded, **params)
        assert page.status == 200
        assert page.stats[1] == expected

    def test_both_bounds_are_inclusive(self, client, user_id):
        for day in ("2025-01-09", "2025-01-10", "2025-01-20", "2025-01-21"):
            add_expense(user_id, 10, "Food", day, f"on {day}")
        page = get_profile(
            client, start_date="2025-01-10", end_date="2025-01-20"
        )
        assert page.descriptions == ["on 2025-01-20", "on 2025-01-10"]
        assert page.stats == ("₹20.00", "2", "Food")

    def test_range_spanning_years_includes_both_sides(self, client, user_id):
        add_expense(user_id, 10, "Food", "2024-12-31", "old year")
        add_expense(user_id, 20, "Food", "2025-01-01", "new year")
        page = get_profile(
            client, start_date="2024-12-31", end_date="2025-01-01"
        )
        assert page.descriptions == ["new year", "old year"]

    def test_leap_day_is_a_valid_date(self, client, user_id):
        add_expense(user_id, 10, "Food", "2024-02-29", "leap")
        page = get_profile(
            client, start_date="2024-02-29", end_date="2024-02-29"
        )
        assert page.status == 200
        assert page.descriptions == ["leap"]


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

BAD_VALUES = [
    "banana",
    "2025-02-30",
    "2025-02-29",
    "2025-13-01",
    "2025-00-10",
    "20250301",
    "2025-3-1",
    "01-03-2025",
    "2025/03/01",
    "2025-W10-1",
    "2025-03-01T00:00:00",
    "' OR '1'='1",
    "2025-03-01'; DROP TABLE expenses; --",
    "9" * 2000,
]


class TestValidation:
    @pytest.mark.parametrize("param", ["start_date", "end_date"])
    @pytest.mark.parametrize("value", BAD_VALUES)
    def test_invalid_date_returns_400_with_error_and_unfiltered_data(
        self, seeded, param, value
    ):
        page = get_profile(seeded, **{param: value})
        assert page.status == 400
        assert page.errors, "Expected an error message on the page"
        assert_unfiltered_seed(page)

    def test_one_invalid_value_discards_the_valid_one_too(self, seeded):
        page = get_profile(seeded, start_date=seed_day(18), end_date="banana")
        assert page.status == 400
        assert_unfiltered_seed(page)

    @pytest.mark.parametrize("start, end", [
        (seed_day(10), seed_day(1)),
        (seed_day(2), seed_day(1)),
        ("2026-01-01", "2025-12-31"),
    ])
    def test_start_after_end_returns_400_with_unfiltered_data(
        self, seeded, start, end
    ):
        page = get_profile(seeded, start_date=start, end_date=end)
        assert page.status == 400
        assert page.errors, "Expected an error message on the page"
        assert_unfiltered_seed(page)

    @pytest.mark.parametrize("start, end", [
        ("banana", seed_day(10)),
        (seed_day(1), "2025-02-30"),
        (seed_day(10), seed_day(1)),
    ])
    def test_rejected_values_stay_in_the_inputs(self, seeded, start, end):
        page = get_profile(seeded, start_date=start, end_date=end)
        assert page.status == 400
        assert page.value("start_date") == start
        assert page.value("end_date") == end

    def test_markup_in_rejected_value_is_escaped(self, seeded):
        payload = '"><script>alert(1)</script>'
        page = get_profile(seeded, start_date=payload)
        assert page.status == 400
        assert "<script>alert(1)</script>" not in page.html
        assert page.value("start_date") == payload


# ------------------------------------------------------------------ #
# Form, Clear link and empty states                                   #
# ------------------------------------------------------------------ #

class TestTemplate:
    def test_filter_form_is_a_labelled_get_form(self, seeded):
        page = get_profile(seeded)
        forms = [
            f for f in page.root.find_all("form")
            if f.attrs.get("action") == "/profile"
        ]
        assert len(forms) == 1, "Expected one filter form posting to /profile"
        assert forms[0].attrs.get("method", "get").lower() == "get"
        for name in ("start_date", "end_date"):
            field = page.input(name)
            assert field.attrs.get("type") == "date"
            labelled = field.parent.tag == "label" or any(
                label.attrs.get("for") == field.attrs.get("id") and label.text
                for label in forms[0].find_all("label")
            )
            assert labelled, f"{name} needs a label"
        buttons = [b.text for b in forms[0].find_all("button")]
        buttons += [
            i.attrs.get("value") for i in forms[0].find_all("input")
            if i.attrs.get("type") == "submit"
        ]
        assert "Apply" in buttons

    def test_applied_values_stay_filled_in_after_reload(self, seeded):
        params = {"start_date": seed_day(1), "end_date": seed_day(10)}
        first = get_profile(seeded, **params)
        reloaded = get_profile(seeded, **params)
        for page in (first, reloaded):
            assert page.value("start_date") == seed_day(1)
            assert page.value("end_date") == seed_day(10)
        assert first.stats == reloaded.stats

    def test_inputs_are_blank_without_a_filter(self, seeded):
        page = get_profile(seeded)
        assert page.value("start_date") == ""
        assert page.value("end_date") == ""

    @pytest.mark.parametrize("params", [
        {"start_date": seed_day(1)},
        {"end_date": seed_day(10)},
        {"start_date": seed_day(1), "end_date": seed_day(10)},
    ])
    def test_clear_link_returns_to_unfiltered_page(self, seeded, params):
        page = get_profile(seeded, **params)
        href = page.link("Clear").attrs["href"]
        assert href == "/profile"
        assert_unfiltered_seed(Page(seeded.get(href)))

    def test_clear_link_is_hidden_without_a_filter(self, seeded):
        assert not get_profile(seeded).links("Clear")

    def test_new_user_without_filter_sees_no_expenses_yet(
        self, client, user_id
    ):
        page = get_profile(client)
        assert page.stats == ("₹0.00", "0", "—")
        assert page.html.count(EMPTY_EVER) == 2
        assert EMPTY_RANGE not in page.html

    def test_new_user_with_filter_sees_range_message(self, client, user_id):
        page = get_profile(client, start_date="2025-01-01")
        assert page.status == 200
        assert page.html.count(EMPTY_RANGE) == 2
        assert EMPTY_EVER not in page.html

    def test_user_info_card_is_unaffected_by_filter(self, seeded):
        unfiltered = get_profile(seeded).user_card
        empty = get_profile(
            seeded, start_date="2020-01-01", end_date="2020-01-31"
        ).user_card
        rejected = get_profile(seeded, start_date="banana").user_card
        assert "demo@spendly.com" in unfiltered
        assert unfiltered == empty == rejected

    def test_filtered_page_has_no_inline_styles(self, seeded):
        page = get_profile(seeded, start_date=seed_day(1))
        assert not page.root.find_all("style")
        assert not [n for n in page.root.find_all() if "style" in n.attrs]

    def test_profile_css_uses_no_hardcoded_hex_colours(self, client):
        response = client.get("/static/css/profile.css")
        css = response.get_data(as_text=True)
        response.close()
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        assert not re.findall(r":[^;{}]*#[0-9a-fA-F]{3,8}\b", css)


# ------------------------------------------------------------------ #
# Quick ranges                                                        #
# ------------------------------------------------------------------ #

def preset_params(page, label):
    url = urlsplit(page.link(label).attrs["href"])
    assert url.path == "/profile"
    query = parse_qs(url.query)
    assert set(query) == {"start_date", "end_date"}, (
        "A quick range must set both parameters"
    )
    return {key: values[0] for key, values in query.items()}


class TestQuickRanges:
    @pytest.mark.parametrize("today, starts, end", [
        (date(2026, 12, 13),
         ("2026-12-01", "2026-10-01", "2026-07-01"), "2026-12-31"),
        (date(2025, 3, 15),
         ("2025-03-01", "2025-01-01", "2024-10-01"), "2025-03-31"),
        (date(2026, 1, 31),
         ("2026-01-01", "2025-11-01", "2025-08-01"), "2026-01-31"),
        (date(2024, 2, 1),
         ("2024-02-01", "2023-12-01", "2023-09-01"), "2024-02-29"),
        (date(2025, 4, 30),
         ("2025-04-01", "2025-02-01", "2024-11-01"), "2025-04-30"),
    ])
    def test_quick_ranges_cover_whole_calendar_months(
        self, client, user_id, app_module, monkeypatch, today, starts, end
    ):
        freeze_today(monkeypatch, app_module, today)
        page = get_profile(client)
        for label, start in zip(PRESET_LABELS, starts):
            assert preset_params(page, label) == {
                "start_date": start, "end_date": end
            }, label

    @pytest.mark.parametrize("label, expected", [
        ("This month", ["month end", "month start"]),
        ("Last 3 months",
         ["month end", "month start", "prev month", "3 start"]),
        ("Last 6 months",
         ["month end", "month start", "prev month", "3 start",
          "before 3", "6 start"]),
    ])
    def test_quick_range_link_fills_filters_and_highlights(
        self, client, user_id, app_module, monkeypatch, label, expected
    ):
        freeze_today(monkeypatch, app_module, TODAY)
        for day, description in (
            ("2025-04-01", "next month"),
            ("2025-03-31", "month end"),
            ("2025-03-01", "month start"),
            ("2025-02-28", "prev month"),
            ("2025-01-01", "3 start"),
            ("2024-12-31", "before 3"),
            ("2024-10-01", "6 start"),
            ("2024-09-30", "before 6"),
        ):
            add_expense(user_id, 10, "Food", day, description)

        start_page = get_profile(client)
        params = preset_params(start_page, label)
        page = Page(client.get(start_page.link(label).attrs["href"]))

        assert page.status == 200
        assert page.descriptions == expected
        assert page.stats[1] == str(len(expected))
        assert page.value("start_date") == params["start_date"]
        assert page.value("end_date") == params["end_date"]
        assert page.highlighted_presets == [label]
        assert page.links("Clear"), "A quick range is an active filter"

    @pytest.mark.parametrize("params", [
        {},
        {"start_date": "2025-03-01"},
        {"start_date": "2025-03-02", "end_date": "2025-03-31"},
    ])
    def test_no_quick_range_highlighted_unless_it_matches(
        self, seeded, params
    ):
        assert get_profile(seeded, **params).highlighted_presets == []

    def test_hand_typed_matching_range_is_highlighted(self, seeded):
        page = get_profile(
            seeded, start_date="2025-01-01", end_date="2025-03-31"
        )
        assert page.highlighted_presets == ["Last 3 months"]


# ------------------------------------------------------------------ #
# List limit and percentages within a range                           #
# ------------------------------------------------------------------ #

class TestLimitAndTotals:
    def test_list_is_capped_at_10_but_totals_cover_whole_range(
        self, client, user_id
    ):
        for day in range(1, 16):
            add_expense(
                user_id, 10, "Food", f"2025-01-{day:02d}", f"item {day}"
            )
        add_expense(user_id, 999, "Bills", "2025-02-01", "outside")
        page = get_profile(
            client, start_date="2025-01-01", end_date="2025-01-31"
        )
        assert page.descriptions == [f"item {d}" for d in range(15, 5, -1)]
        assert page.stats == ("₹150.00", "15", "Food")
        assert page.breakdown == [("Food", 100)]

    def test_limit_applies_after_filtering(self, client, user_id):
        add_expense(user_id, 10, "Food", "2025-01-05", "older one")
        for day in range(1, 13):
            add_expense(
                user_id, 10, "Food", f"2025-02-{day:02d}", f"newer {day}"
            )
        page = get_profile(client, end_date="2025-01-31")
        assert page.descriptions == ["older one"]

    @pytest.mark.parametrize("amounts", [
        [1, 1, 1],
        [1, 1, 1, 1, 1, 1],
        [33.33, 33.33, 33.34],
        [1000, 1, 1, 1],
    ])
    def test_percentages_sum_to_100_within_range(
        self, client, user_id, amounts
    ):
        categories = [
            "Food", "Transport", "Bills", "Health", "Shopping", "Other"
        ]
        for category, amount in zip(categories, amounts):
            add_expense(user_id, amount, category, "2025-01-15", category)
        add_expense(user_id, 500, "Entertainment", "2025-02-15", "outside")
        page = get_profile(
            client, start_date="2025-01-01", end_date="2025-01-31"
        )
        assert len(page.breakdown) == len(amounts)
        assert sum(pct for _, pct in page.breakdown) == 100
        assert "Entertainment" not in dict(page.breakdown)


# ------------------------------------------------------------------ #
# Auth and data isolation                                             #
# ------------------------------------------------------------------ #

class TestAuth:
    @pytest.mark.parametrize("params", [
        {"start_date": "2025-03-01", "end_date": "2025-03-31"},
        {"start_date": "2025-03-01"},
        {"start_date": "banana"},
        {"start_date": "2025-03-31", "end_date": "2025-03-01"},
    ])
    def test_logged_out_filtered_url_redirects_to_login(self, client, params):
        response = client.get("/profile", query_string=params)
        assert response.status_code == 302
        assert urlsplit(response.headers["Location"]).path == "/login"

    def test_filtered_url_redirects_after_logout(self, seeded):
        seeded.get("/logout")
        response = seeded.get(
            "/profile", query_string={"start_date": seed_day(1)}
        )
        assert response.status_code == 302
        assert urlsplit(response.headers["Location"]).path == "/login"

    def test_filter_only_covers_the_session_users_expenses(
        self, client, user_id
    ):
        other = db.create_user("Other", "other@example.com", "password123")
        add_expense(user_id, 10, "Food", "2025-01-15", "mine")
        add_expense(other, 900, "Bills", "2025-01-15", "not mine")
        page = get_profile(
            client,
            start_date="2025-01-01",
            end_date="2025-01-31",
            user_id=other,
        )
        assert page.descriptions == ["mine"]
        assert page.stats == ("₹10.00", "1", "Food")
        assert page.breakdown == [("Food", 100)]


# ------------------------------------------------------------------ #
# No side effects                                                     #
# ------------------------------------------------------------------ #

class TestNoSideEffects:
    @pytest.mark.parametrize("params", [
        {},
        {"start_date": seed_day(1), "end_date": seed_day(10)},
        {"start_date": "2020-01-01", "end_date": "2020-01-31"},
        {"start_date": "banana"},
        {"start_date": seed_day(10), "end_date": seed_day(1)},
        {"end_date": "'; DELETE FROM expenses; --"},
    ])
    def test_filtering_never_changes_data(self, seeded, params):
        before = snapshot()
        get_profile(seeded, **params)
        assert snapshot() == before

    def test_filtered_view_does_not_persist_to_next_visit(self, seeded):
        get_profile(seeded, start_date=seed_day(22), end_date=seed_day(22))
        page = get_profile(seeded)
        assert_unfiltered_seed(page)
        assert page.value("start_date") == ""


# ------------------------------------------------------------------ #
# Query helpers                                                       #
# ------------------------------------------------------------------ #

class TestQueryHelpers:
    @pytest.mark.parametrize("helper", [
        db.get_summary_stats,
        db.get_recent_transactions,
        db.get_category_breakdown,
    ])
    def test_helper_bounds_default_to_all_time(
        self, client, user_id, helper
    ):
        add_expense(user_id, 10, "Food", "1999-01-01", "old")
        add_expense(user_id, 20, "Bills", "2099-12-31", "future")
        assert helper(user_id) == helper(
            user_id, start_date=None, end_date=None
        )

    def test_helpers_apply_inclusive_bounds(self, client, user_id):
        add_expense(user_id, 10, "Food", "2025-01-01", "first")
        add_expense(user_id, 20, "Bills", "2025-01-31", "last")
        add_expense(user_id, 40, "Other", "2025-02-01", "outside")
        bounds = {"start_date": "2025-01-01", "end_date": "2025-01-31"}

        stats = db.get_summary_stats(user_id, **bounds)
        rows = db.get_recent_transactions(user_id, **bounds)
        breakdown = db.get_category_breakdown(user_id, **bounds)

        assert stats["total_spent"] == 30
        assert stats["transaction_count"] == 2
        assert [r["description"] for r in rows] == ["last", "first"]
        assert [c["name"] for c in breakdown] == ["Bills", "Food"]

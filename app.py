import os
import re
import sqlite3
from datetime import date, timedelta

from flask import Flask, abort, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    delete_expense as delete_expense_row,
    get_category_breakdown,
    get_expense,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_email,
    get_user_by_id,
    get_user_profile,
    init_db,
    seed_db,
    update_expense,
)

app = Flask(__name__)
# The fallback is for local development only; set SECRET_KEY in production.
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-insecure-key-change-me")

with app.app_context():
    init_db()
    # Set SEED_DEMO_USER=0 in production: the demo password is public.
    if os.environ.get("SEED_DEMO_USER", "1") != "0":
        seed_db()


@app.context_processor
def inject_current_user():
    """Expose the logged-in user (or None) to every template."""
    user_id = session.get("user_id")
    return {"current_user": get_user_by_id(user_id) if user_id else None}


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


def _validate_registration(name, email, password, confirm_password):
    """Return an error message for invalid registration input, else None."""
    if not name:
        return "Name is required."
    if not email:
        return "Email is required."
    local, sep, domain = email.partition("@")
    if not (sep and local and domain):
        return "Enter a valid email address."
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if password != confirm_password:
        return "Passwords do not match."
    return None


def _is_iso_date(value):
    """True if value is a real date written as YYYY-MM-DD."""
    # fromisoformat also accepts forms like 20260101, so compare back.
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _validate_date_range(start_raw, end_raw):
    """Return (start_date, end_date, error) for the profile date filter.

    A bound is None when empty. Invalid input gives (None, None, message).
    """
    for value in (start_raw, end_raw):
        if value and not _is_iso_date(value):
            return None, None, "Enter dates in YYYY-MM-DD format."
    if start_raw and end_raw and start_raw > end_raw:
        return None, None, "The From date must be on or before the To date."
    return start_raw or None, end_raw or None, None


def _validate_expense(amount, category, expense_date, description):
    """Return an error message for invalid expense input, else None."""
    if not amount:
        return "Amount is required."
    if not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?|\.[0-9]{1,2}", amount):
        return "Enter the amount as a plain number with up to 2 decimals."
    if not 0 < float(amount) <= 10_000_000:
        return "Amount must be more than 0 and at most 10,000,000."
    if category not in CATEGORIES:
        return "Choose a category."
    if not _is_iso_date(expense_date):
        return "Enter a date in YYYY-MM-DD format."
    if len(description) > 200:
        return "Description must be at most 200 characters."
    return None


def _date_presets(today):
    """Return the quick ranges as dicts of label, start_date and end_date.

    Each covers whole calendar months, ending with the current one.
    """
    next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    end_date = (next_month - timedelta(days=1)).isoformat()

    presets = []
    for label, months in (
        ("This month", 1),
        ("Last 3 months", 3),
        ("Last 6 months", 6),
    ):
        # Count in months since year 0 so the range can cross into last year.
        year, month = divmod(today.year * 12 + today.month - months, 12)
        presets.append({
            "label": label,
            "start_date": date(year, month + 1, 1).isoformat(),
            "end_date": end_date,
        })
    return presets


def _is_logged_in():
    """True if the session holds a valid user id; a stale id is cleared."""
    user_id = session.get("user_id")
    if user_id is None:
        return False
    if get_user_by_id(user_id) is None:
        session.clear()
        return False
    return True


@app.route("/register", methods=["GET", "POST"])
def register():
    if _is_logged_in():
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    error = _validate_registration(name, email, password, confirm_password)
    if error is None and get_user_by_email(email) is not None:
        error = "An account with that email already exists."
    if error is None:
        try:
            create_user(name, email, password)
        except sqlite3.IntegrityError:
            error = "An account with that email already exists."

    if error:
        return render_template(
            "register.html", error=error, name=name, email=email
        ), 400
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if _is_logged_in():
            return redirect(url_for("profile"))
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = get_user_by_email(email) if email else None
    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template(
            "login.html", error="Invalid email or password.", email=email
        ), 400

    session.clear()
    session["user_id"] = user["id"]
    return redirect(url_for("profile"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/profile")
def profile():
    if not _is_logged_in():
        return redirect(url_for("login"))

    user_id = session["user_id"]
    start_raw = request.args.get("start_date", "")
    end_raw = request.args.get("end_date", "")
    start_date, end_date, error = _validate_date_range(start_raw, end_raw)
    bounds = {"start_date": start_date, "end_date": end_date}

    return render_template(
        "profile.html",
        user=get_user_profile(user_id),
        stats=get_summary_stats(user_id, **bounds),
        transactions=get_recent_transactions(user_id, **bounds),
        breakdown=get_category_breakdown(user_id, **bounds),
        error=error,
        start_date=start_raw,
        end_date=end_raw,
        presets=_date_presets(date.today()),
        filter_active=bool(start_date or end_date),
        show_clear=bool(start_raw or end_raw),
    ), 400 if error else 200


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    if not _is_logged_in():
        return redirect(url_for("login"))

    if request.method == "GET":
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            expense_date=date.today().isoformat(),
        )

    amount = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    error = _validate_expense(amount, category, expense_date, description)
    if error:
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            error=error,
            amount=amount,
            category=category,
            expense_date=expense_date,
            description=description,
        ), 400

    create_expense(
        session["user_id"],
        float(amount),
        category,
        expense_date,
        description or None,
    )
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    if not _is_logged_in():
        return redirect(url_for("login"))

    # Ownership comes first: other users' ids are 404 whatever was submitted.
    expense = get_expense(id, session["user_id"])
    if expense is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "edit_expense.html",
            categories=CATEGORIES,
            expense_id=id,
            amount=f"{expense['amount']:.2f}",
            category=expense["category"],
            expense_date=expense["date"],
            description=expense["description"] or "",
        )

    amount = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    error = _validate_expense(amount, category, expense_date, description)
    if error:
        return render_template(
            "edit_expense.html",
            categories=CATEGORIES,
            expense_id=id,
            error=error,
            amount=amount,
            category=category,
            expense_date=expense_date,
            description=description,
        ), 400

    updated = update_expense(
        id,
        session["user_id"],
        float(amount),
        category,
        expense_date,
        description or None,
    )
    if not updated:
        abort(404)
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete", methods=["GET", "POST"])
def delete_expense(id):
    if not _is_logged_in():
        return redirect(url_for("login"))

    expense = get_expense(id, session["user_id"])
    if expense is None:
        abort(404)

    # A GET only asks for confirmation; nothing is deleted without a POST.
    if request.method == "GET":
        return render_template(
            "delete_expense.html", expense_id=id, expense=expense
        )

    if not delete_expense_row(id, session["user_id"]):
        abort(404)
    return redirect(url_for("profile"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)

import os
import sqlite3

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
    create_user,
    get_db,
    get_user_by_email,
    get_user_by_id,
    init_db,
    seed_db,
)

app = Flask(__name__)
# The fallback is for local development only; set SECRET_KEY in production.
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-insecure-key-change-me")

with app.app_context():
    init_db()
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


# ------------------------------------------------------------------ #
# Profile placeholder data (Step 4) — replaced by real queries in     #
# Step 5. Pure Python: no database access here.                       #
# ------------------------------------------------------------------ #

PROFILE_USER = {
    "name": "Demo User",
    "email": "demo@spendly.com",
    "member_since": "January 2026",
    "initials": "DU",
}

PROFILE_TRANSACTIONS = [
    {"date": "2026-12-09", "description": "Groceries", "category": "Food", "amount": 1240.00},
    {"date": "2026-12-08", "description": "Electricity bill", "category": "Bills", "amount": 2150.00},
    {"date": "2026-12-06", "description": "New shoes", "category": "Shopping", "amount": 1800.00},
    {"date": "2026-12-05", "description": "Movie tickets", "category": "Entertainment", "amount": 600.00},
    {"date": "2026-12-04", "description": "Metro card top-up", "category": "Transport", "amount": 500.00},
    {"date": "2026-12-03", "description": "Pharmacy", "category": "Health", "amount": 380.00},
    {"date": "2026-12-01", "description": "Dinner out", "category": "Food", "amount": 960.00},
]


def _summarise(transactions):
    """Return (stats, breakdown) computed from a list of transaction dicts."""
    totals = {}
    for txn in transactions:
        totals[txn["category"]] = totals.get(txn["category"], 0) + txn["amount"]

    grand_total = sum(totals.values())
    breakdown = [
        {
            "category": category,
            "total": total,
            "percent": round(total / grand_total * 100) if grand_total else 0,
        }
        for category, total in sorted(
            totals.items(), key=lambda item: item[1], reverse=True
        )
    ]
    stats = {
        "total": grand_total,
        "count": len(transactions),
        "top_category": breakdown[0]["category"] if breakdown else "—",
    }
    return stats, breakdown


@app.route("/profile")
def profile():
    if not _is_logged_in():
        return redirect(url_for("login"))

    stats, breakdown = _summarise(PROFILE_TRANSACTIONS)
    return render_template(
        "profile.html",
        user=PROFILE_USER,
        stats=stats,
        transactions=PROFILE_TRANSACTIONS,
        breakdown=breakdown,
    )


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)

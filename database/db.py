"""SQLite data layer for Spendly: connection, schema and development seed data."""

import os
import sqlite3
from datetime import date, datetime
from pathlib import Path

from werkzeug.security import generate_password_hash

# Set DATABASE_PATH in production to a file on persistent storage.
DB_PATH = Path(
    os.environ.get("DATABASE_PATH")
    or Path(__file__).resolve().parent.parent / "expense_tracker.db"
)

CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)


def get_db():
    """Return a new connection with named row access and foreign keys enabled.

    The caller is responsible for closing it.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create the tables if they do not exist. Safe to call repeatedly."""
    conn = get_db()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT NOT NULL,
                email         TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at    TEXT DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL REFERENCES users (id),
                amount      REAL NOT NULL,
                category    TEXT NOT NULL,
                date        TEXT NOT NULL,
                description TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            )
            """
        )
    finally:
        conn.close()


def seed_db():
    """Insert a demo user and sample expenses, only if there are no users yet."""
    # (day of month, amount, category, description)
    # Days stop at 26 so that they exist in every month.
    sample_expenses = [
        (1, 450.00, "Food", "Groceries"),
        (4, 120.00, "Transport", "Metro card top-up"),
        (7, 1850.00, "Bills", "Electricity bill"),
        (10, 600.00, "Health", "Pharmacy"),
        (14, 350.00, "Entertainment", "Movie tickets"),
        (18, 2200.00, "Shopping", "New shoes"),
        (22, 250.00, "Other", "Gift wrapping"),
        (26, 320.50, "Food", "Dinner out"),
    ]

    conn = get_db()
    try:
        if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return

        today = date.today()

        # One transaction: a failure leaves no half-seeded database behind.
        with conn:
            cursor = conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (
                    "Demo User",
                    "demo@spendly.com",
                    generate_password_hash("demo123"),
                ),
            )
            user_id = cursor.lastrowid

            conn.executemany(
                """
                INSERT INTO expenses
                    (user_id, amount, category, date, description)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        user_id,
                        amount,
                        category,
                        today.replace(day=day).isoformat(),
                        description,
                    )
                    for day, amount, category, description in sample_expenses
                ],
            )
    finally:
        conn.close()


def get_user_by_email(email):
    """Return the user row with this email, or None if there is none."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
    finally:
        conn.close()


def get_user_by_id(user_id):
    """Return the user row with this id, or None if there is none."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()


def create_user(name, email, password):
    """Insert a user with a hashed password and return the new user id.

    Raises sqlite3.IntegrityError if the email is already registered.
    """
    conn = get_db()
    try:
        with conn:
            cursor = conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            )
        return cursor.lastrowid
    finally:
        conn.close()


def create_expense(user_id, amount, category, expense_date, description):
    """Insert an expense and return its id. description may be None."""
    conn = get_db()
    try:
        with conn:
            cursor = conn.execute(
                "INSERT INTO expenses "
                "(user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, amount, category, expense_date, description),
            )
        return cursor.lastrowid
    finally:
        conn.close()


def get_expense(expense_id, user_id):
    """Return this user's expense with this id, or None if there is none."""
    # Larger ids cannot exist, and sqlite3 raises OverflowError on them.
    if expense_id > 2**63 - 1:
        return None
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, amount, category, date, description FROM expenses "
            "WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()
    finally:
        conn.close()


def update_expense(
    expense_id, user_id, amount, category, expense_date, description
):
    """Update this user's expense. Return True if a row changed.

    description may be None.
    """
    conn = get_db()
    try:
        with conn:
            cursor = conn.execute(
                "UPDATE expenses "
                "SET amount = ?, category = ?, date = ?, description = ? "
                "WHERE id = ? AND user_id = ?",
                (
                    amount,
                    category,
                    expense_date,
                    description,
                    expense_id,
                    user_id,
                ),
            )
        return cursor.rowcount == 1
    finally:
        conn.close()


def delete_expense(expense_id, user_id):
    """Delete this user's expense. Return True if a row was deleted."""
    # Larger ids cannot exist, and sqlite3 raises OverflowError on them.
    if expense_id > 2**63 - 1:
        return False
    conn = get_db()
    try:
        with conn:
            cursor = conn.execute(
                "DELETE FROM expenses WHERE id = ? AND user_id = ?",
                (expense_id, user_id),
            )
        return cursor.rowcount == 1
    finally:
        conn.close()


def get_user_profile(user_id):
    """Return the profile card data for a user, or None if there is none.

    Keys: name, email, member_since ("Month YYYY"), initials.
    """
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    created = datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S")
    initials = "".join(word[0] for word in row["name"].split()[:2]).upper()
    return {
        "name": row["name"],
        "email": row["email"],
        "member_since": created.strftime("%B %Y"),
        "initials": initials,
    }


# === BEGIN SECTION: summary-stats ===
def get_summary_stats(user_id, start_date=None, end_date=None):
    """Return total_spent, transaction_count and top_category for a user.

    A user with no matching expenses gets zeros and "—" as the top category.
    Optional start_date and end_date (YYYY-MM-DD) are inclusive bounds.
    """
    conn = get_db()
    try:
        totals = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total_spent,
                   COUNT(*) AS transaction_count
            FROM expenses
            WHERE user_id = ?
              AND (? IS NULL OR date >= ?)
              AND (? IS NULL OR date <= ?)
            """,
            (user_id, start_date, start_date, end_date, end_date),
        ).fetchone()
        top = conn.execute(
            """
            SELECT category
            FROM expenses
            WHERE user_id = ?
              AND (? IS NULL OR date >= ?)
              AND (? IS NULL OR date <= ?)
            GROUP BY category
            ORDER BY SUM(amount) DESC, category ASC
            LIMIT 1
            """,
            (user_id, start_date, start_date, end_date, end_date),
        ).fetchone()
    finally:
        conn.close()

    if totals["transaction_count"] == 0:
        return {"total_spent": 0, "transaction_count": 0, "top_category": "—"}

    return {
        "total_spent": round(float(totals["total_spent"]), 2),
        "transaction_count": totals["transaction_count"],
        "top_category": top["category"],
    }
# === END SECTION: summary-stats ===


# === BEGIN SECTION: recent-transactions ===
def get_recent_transactions(user_id, limit=10, start_date=None, end_date=None):
    """Return the user's newest expenses, newest date first.

    Each item is a dict with id, date, description, category and amount.
    Optional start_date and end_date (YYYY-MM-DD) are inclusive bounds.
    """
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            "WHERE user_id = ? "
            "AND (? IS NULL OR date >= ?) "
            "AND (? IS NULL OR date <= ?) "
            "ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, start_date, start_date, end_date, end_date, limit),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "id": row["id"],
            "date": row["date"],
            "description": row["description"],
            "category": row["category"],
            "amount": round(float(row["amount"]), 2),
        }
        for row in rows
    ]
# === END SECTION: recent-transactions ===


# === BEGIN SECTION: category-breakdown ===
def get_category_breakdown(user_id, start_date=None, end_date=None):
    """Return per-category totals, largest first.

    Each item is a dict with name, amount and pct. pct values are integers
    that sum to 100; the largest category absorbs any rounding remainder.
    Optional start_date and end_date (YYYY-MM-DD) are inclusive bounds.
    """
    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT category, SUM(amount) AS total
            FROM expenses
            WHERE user_id = ?
              AND (? IS NULL OR date >= ?)
              AND (? IS NULL OR date <= ?)
            GROUP BY category
            ORDER BY SUM(amount) DESC, category ASC
            """,
            (user_id, start_date, start_date, end_date, end_date),
        ).fetchall()
    finally:
        conn.close()

    grand_total = sum(row[1] for row in rows)
    if not rows or grand_total <= 0:
        return []

    breakdown = []
    for row in rows:
        amount = round(float(row[1]), 2)
        pct = int(round(amount / grand_total * 100))
        breakdown.append({"name": row[0], "amount": amount, "pct": pct})

    breakdown[0]["pct"] += 100 - sum(item["pct"] for item in breakdown)
    return breakdown
# === END SECTION: category-breakdown ===

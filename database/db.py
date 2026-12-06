"""SQLite data layer for Spendly: connection, schema and development seed data."""

import sqlite3
from datetime import date
from pathlib import Path

from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).resolve().parent.parent / "expense_tracker.db"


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

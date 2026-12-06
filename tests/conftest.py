import importlib
import sqlite3

import pytest

import database.db as db


@pytest.fixture(scope="session")
def app_module(tmp_path_factory):
    """Import app.py with DB_PATH pointed at a throwaway file.

    app.py runs init_db()/seed_db() at import time, so it must never be
    imported at the top level of a test module: that would hit the real
    expense_tracker.db.
    """
    mp = pytest.MonkeyPatch()
    mp.setattr(db, "DB_PATH", tmp_path_factory.mktemp("import") / "import.db")
    module = importlib.import_module("app")
    yield module
    mp.undo()


@pytest.fixture
def client(app_module, tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@pytest.fixture
def user_rows():
    """Return a function that fetches user rows from the current test DB."""

    def fetch(email=None):
        conn = sqlite3.connect(db.DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            if email is None:
                return conn.execute("SELECT * FROM users").fetchall()
            return conn.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchall()
        finally:
            conn.close()

    return fetch

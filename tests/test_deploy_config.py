"""Environment-variable settings used in production."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("seed_setting, expected_users", [(None, 1), ("0", 0)])
def test_database_path_and_demo_seed_settings(
    tmp_path, seed_setting, expected_users
):
    db_file = tmp_path / "configured.db"
    env = {k: v for k, v in os.environ.items() if k != "SEED_DEMO_USER"}
    env["DATABASE_PATH"] = str(db_file)
    if seed_setting is not None:
        env["SEED_DEMO_USER"] = seed_setting

    # A fresh interpreter, because both settings are read at import time.
    subprocess.run([sys.executable, "-c", "import app"], cwd=ROOT, env=env, check=True)

    conn = sqlite3.connect(db_file)
    try:
        users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()
    assert users == expected_users

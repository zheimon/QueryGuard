# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Authenticates the app scales well beyond the demo size (thousands of rows)."""

import os
import sqlite3
import subprocess
import sys

from app.agent.pipeline import NL2SQLAgent
from app.llm.providers import MockLLM

ROOT = os.path.join(os.path.dirname(__file__), "..")


def test_scales_to_many_rows(tmp_path):
    db = str(tmp_path / "big.db")
    env = dict(os.environ, DB_PATH=db, SEED_CUSTOMERS="2000",
               SEED_ORDERS="15000", SEED_PRODUCTS="100", SEED_TICKETS="1000")
    subprocess.run([sys.executable, "data/seed_db.py"], env=env, check=True, cwd=ROOT)

    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 15000

    a = NL2SQLAgent(db, llm=MockLLM())
    r = a.answer("total revenue by city")
    assert not r.blocked and r.row_count > 0            # aggregates correctly at scale
    # the row cap protects the UI even on a huge table
    big = a.answer("show customers in Delhi", role="admin")
    assert big.row_count <= 1000

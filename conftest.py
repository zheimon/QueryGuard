# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Pytest bootstrap: ensure the synthetic database exists before any test module is
imported. Some test modules build the schema retriever at import time, so this must
run at collection — putting it at conftest module level (imported before test
collection) guarantees the DB is present even on a fresh clone that hasn't run
`python data/seed_db.py` yet.
"""

import os
import subprocess
import sys

_ROOT = os.path.dirname(__file__)
_DB = os.path.join(_ROOT, "data", "company.db")

if not os.path.exists(_DB):
    subprocess.run([sys.executable, os.path.join("data", "seed_db.py")],
                   cwd=_ROOT, check=True)

# --- auth test isolation ---
# Use a throwaway auth DB so tests start with no users, and make the shared test
# account an admin (so tests that pass a role param exercise the full governance).
# Set BEFORE app.config is imported by any test module (conftest loads first).
_AUTH_DB = os.path.join(_ROOT, "data", "auth_test.db")
os.environ["AUTH_DB_PATH"] = _AUTH_DB
os.environ["ADMIN_EMAILS"] = "tester@example.com"
os.environ["AUTH_SECRET"] = "test-secret-not-for-production"
if os.path.exists(_AUTH_DB):
    os.remove(_AUTH_DB)


def auth_client():
    """A TestClient signed in as the admin test account (Bearer token set by default)."""
    from fastapi.testclient import TestClient

    from app.api.main import app
    c = TestClient(app)
    c.post("/auth/register", json={"email": "tester@example.com", "password": "Testpass123",
                                   "security_question": "pet", "security_answer": "rex"})
    tok = c.post("/auth/login",
                 json={"email": "tester@example.com", "password": "Testpass123"}).json()["token"]
    c.headers.update({"Authorization": f"Bearer {tok}"})
    return c

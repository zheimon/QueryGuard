# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""The UI is served and wired to the API."""

from fastapi.testclient import TestClient

from app.api.main import app

client = TestClient(app)


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "QueryGuard" in r.text
    assert "/query" in r.text          # UI actually calls the API
    assert "role" in r.text            # role selector present

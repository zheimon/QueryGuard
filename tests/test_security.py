# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Zero-retention security: audit is clearable, and a BYO key is never stored/leaked."""

from conftest import auth_client

client = auth_client()   # signed in as the admin test account


def test_audit_clear_endpoint():
    client.post("/query", json={"question": "how many customers", "role": "analyst"})
    assert len(client.get("/audit").json()["entries"]) > 0
    assert client.delete("/audit").json()["cleared"] is True
    assert client.get("/audit").json()["entries"] == []


def test_byo_key_never_stored_or_leaked():
    secret = "sk-TESTSECRET-must-not-persist-9999"
    client.delete("/audit")
    r = client.post("/query", json={
        "question": "how many customers", "role": "analyst",
        "llm": {"provider": "openai_compat", "base_url": "http://127.0.0.1:9",
                "api_key": secret, "model": "x"}})
    assert r.status_code == 200            # graceful, never a 500
    assert r.json()["blocked"] is True     # unreachable endpoint -> clean block
    # the secret must appear NOWHERE the server retains
    assert secret not in repr(client.get("/audit").json())
    assert secret not in repr(r.json())


def test_config_exposes_auth_and_languages():
    cfg = client.get("/config").json()
    assert cfg["auth_required"] is True               # user accounts always gate the app
    assert cfg["languages"] == ["en", "de", "ja", "nl"]


def test_protected_routes_require_login():
    from fastapi.testclient import TestClient

    from app.api.main import app
    anon = TestClient(app)                            # no Authorization header
    assert anon.post("/query", json={"question": "how many customers"}).status_code == 401
    assert anon.get("/audit").status_code == 401
    assert anon.get("/schema").status_code == 401

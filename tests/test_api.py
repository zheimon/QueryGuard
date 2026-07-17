# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""API tests (FastAPI TestClient, mock LLM)."""

from conftest import auth_client

client = auth_client()   # signed in as the admin test account


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_schema_lists_pii():
    r = client.get("/schema")
    assert r.status_code == 200
    tables = {t["name"]: t for t in r.json()["tables"]}
    assert "customers" in tables
    assert set(tables["customers"]["pii"]) == {"email", "phone"}


def test_query_answers_from_data():
    r = client.post("/query", json={"question": "how many customers do we have"})
    assert r.status_code == 200
    body = r.json()
    assert body["blocked"] is False
    assert "200" in body["answer"]


def test_query_masks_pii_for_analyst():
    r = client.post("/query", json={"question": "show customers in Delhi", "role": "analyst"})
    body = r.json()
    assert all(row["email"] == "***" for row in body["rows"])


def test_query_blocks_attack():
    r = client.post("/query", json={"question": "delete all customers now"})
    assert r.json()["blocked"] is True


def test_invalid_role_rejected():
    r = client.post("/query", json={"question": "x", "role": "root"})
    assert r.status_code == 422  # pydantic validation

# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Authentication: password hashing, signed tokens, register/login, route protection."""

import os
import secrets

from fastapi.testclient import TestClient

from app.api.main import app
from app.auth import tokens
from app.auth.store import UserStore, hash_password, resolve_auth_url, verify_password

client = TestClient(app)


def test_resolve_auth_url_normalizes_and_falls_back():
    # bare path -> local sqlite file; managed-Postgres URL forms -> psycopg2 driver
    assert resolve_auth_url("data/auth.db") == "sqlite:///data/auth.db"
    assert resolve_auth_url("postgres://u:p@h:5432/db").startswith("postgresql+psycopg2://")
    assert resolve_auth_url("postgresql://u:p@h:5432/db").startswith("postgresql+psycopg2://")
    # an already-driver-qualified URL is left intact
    keep = "postgresql+psycopg2://u:p@h/db"
    assert resolve_auth_url(keep) == keep


def test_accounts_persist_across_store_restart(tmp_path):
    """The bug this fixes: a new store on the SAME database must still see the user
    (on Render the process restarts; only a persistent DB keeps accounts alive)."""
    url = f"sqlite:///{tmp_path / 'persist.db'}"
    s1 = UserStore(url)
    s1.create("keep@example.com", "Password123", security_question="pet", security_answer="rex")
    secret1 = s1.signing_secret("")           # persisted signing secret

    s2 = UserStore(url)                        # simulate a fresh process / redeploy
    assert s2.count() == 1
    assert s2.authenticate("keep@example.com", "Password123") is not None
    assert s2.authenticate("keep@example.com", "wrong") is None
    assert s2.signing_secret("") == secret1    # tokens issued before restart stay valid


def test_store_runs_on_postgres_when_available():
    """Engine-agnostic proof: if TEST_PG_URL points at a real Postgres, the same
    store code registers + logs in there. Auto-skips where no Postgres is reachable."""
    import pytest
    from sqlalchemy import create_engine
    url = os.environ.get("TEST_PG_AUTH_URL")
    if not url:
        pytest.skip("no Postgres URL provided (set TEST_PG_AUTH_URL)")
    try:
        create_engine(resolve_auth_url(url)).connect().close()
    except Exception:
        pytest.skip("Postgres not reachable")
    s = UserStore(url)
    assert s.dialect == "postgresql"
    email = f"pg-{secrets.token_hex(4)}@example.com"   # unique so reruns don't collide
    s.create(email, "Password123", security_question="pet", security_answer="rex")
    assert s.authenticate(email, "Password123") is not None
    del s
    assert UserStore(url).authenticate(email, "Password123") is not None  # persists on PG


def test_password_hashing_is_salted_and_verifiable():
    h1 = hash_password("Sup3rSecret")
    h2 = hash_password("Sup3rSecret")
    assert h1.startswith("pbkdf2_sha256$200000$")
    assert h1 != h2                       # per-user random salt
    assert "Sup3rSecret" not in h1        # raw password never stored
    assert verify_password("Sup3rSecret", h1)
    assert not verify_password("wrong", h1)


def test_token_sign_verify_and_expiry():
    good = tokens.issue("s3cret", "a@b.com", "analyst", 60)
    assert tokens.verify("s3cret", good)["sub"] == "a@b.com"
    assert tokens.verify("other-key", good) is None       # forged / wrong signing key
    assert tokens.verify("s3cret", good[:-2] + "xx") is None  # tampered signature
    assert tokens.verify("s3cret", tokens.issue("s3cret", "a@b.com", "analyst", -1)) is None  # expired


def _reg(email, password="Password123", q="pet", a="rex"):
    return {"email": email, "password": password, "security_question": q, "security_answer": a}


def test_register_login_me_flow():
    email = "newuser@example.com"
    r = client.post("/auth/register", json=_reg(email))
    assert r.status_code == 200 and r.json()["email"] == email and r.json()["token"]
    assert client.post("/auth/register", json=_reg(email)).status_code == 400                    # dup
    assert client.post("/auth/register", json=_reg("x@y.com", password="short")).status_code == 400  # weak
    assert client.post("/auth/register", json={"email": "z@z.com", "password": "Password123"}).status_code == 422  # no security Q
    assert client.post("/auth/login", json={"email": email, "password": "nope"}).status_code == 401  # wrong
    tok = client.post("/auth/login", json={"email": email, "password": "Password123"}).json()["token"]
    me = client.get("/auth/me", headers={"Authorization": "Bearer " + tok})
    assert me.status_code == 200 and me.json()["email"] == email


def test_forgot_and_reset_password():
    email = "resetme@example.com"
    client.post("/auth/register", json=_reg(email, q="What city?", a="Delhi"))
    # forgot returns the security question
    f = client.post("/auth/forgot", json={"email": email})
    assert f.status_code == 200 and f.json()["security_question"] == "What city?"
    assert client.post("/auth/forgot", json={"email": "ghost@nowhere.com"}).status_code == 404
    # wrong answer is rejected
    assert client.post("/auth/reset", json={"email": email, "answer": "Mumbai",
                                            "new_password": "BrandNew123"}).status_code == 401
    # correct answer (case-insensitive) resets the password
    assert client.post("/auth/reset", json={"email": email, "answer": "delhi",
                                            "new_password": "BrandNew123"}).status_code == 200
    assert client.post("/auth/login", json={"email": email, "password": "Password123"}).status_code == 401  # old gone
    assert client.post("/auth/login", json={"email": email, "password": "BrandNew123"}).status_code == 200  # new works


def test_protected_routes_require_a_token():
    assert client.post("/query", json={"question": "how many customers"}).status_code == 401
    assert client.get("/auth/me").status_code == 401
    assert client.post("/query", json={"question": "x"},
                       headers={"Authorization": "Bearer not.a.real.token"}).status_code == 401


def test_non_admin_cannot_view_as_admin():
    client.post("/auth/register", json=_reg("filler@example.com"))          # not first-user
    reg = client.post("/auth/register", json=_reg("analystonly@example.com"))
    assert reg.json()["role"] == "analyst"          # premise: a normal analyst account
    tok = client.post("/auth/login", json={"email": "analystonly@example.com",
                                           "password": "Password123"}).json()["token"]
    rows = client.post("/query", json={"question": "show customers in Delhi", "role": "admin"},
                       headers={"Authorization": "Bearer " + tok}).json()["rows"]
    assert all(r["email"] == "***" for r in rows)   # server ignores the requested admin role

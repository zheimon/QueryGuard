# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
User store + password hashing.

Passwords are hashed with PBKDF2-HMAC-SHA256 (OWASP-recommended): a fresh 16-byte
random salt per user and 200,000 iterations. The stored form is
    pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>
Verification is constant-time (hmac.compare_digest). Raw passwords are never stored,
never logged, never returned.

Storage is engine-agnostic (SQLAlchemy Core): it runs on SQLite for local dev and
on Postgres in production. Point it at a persistent database with AUTH_DATABASE_URL
(e.g. a free managed Postgres) so accounts survive restarts and redeploys; with no
URL set it falls back to a local SQLite file.
"""

from __future__ import annotations

import datetime
import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass

from sqlalchemy import (
    Column, Integer, MetaData, String, Table, Text, UniqueConstraint,
    create_engine, func, insert, inspect, select, text, update,
)
from sqlalchemy.exc import IntegrityError

_ALGO = "pbkdf2_sha256"
_ITERATIONS = 200_000
_SALT_BYTES = 16
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return f"{_ALGO}${_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != _ALGO:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def valid_email(email: str) -> bool:
    return bool(_EMAIL_RE.match((email or "").strip()))


def resolve_auth_url(database_url: str = "", db_path: str = "data/auth.db") -> str:
    """Turn config into a SQLAlchemy URL.

    - a full URL (contains '://') is used as-is, with the common 'postgres://' /
      'postgresql://' forms normalized to the psycopg2 driver Render/Neon expect;
    - anything else is treated as a local SQLite file path.
    """
    val = (database_url or "").strip()
    if "://" in val:
        if val.startswith("postgres://"):
            val = "postgresql+psycopg2://" + val[len("postgres://"):]
        elif val.startswith("postgresql://"):
            val = "postgresql+psycopg2://" + val[len("postgresql://"):]
        return val
    return f"sqlite:///{db_path}"


@dataclass
class User:
    id: int
    email: str
    role: str


class UserStore:
    def __init__(self, url_or_path: str):
        # a full SQLAlchemy URL is used as-is; a bare path becomes a local SQLite file
        if "://" in (url_or_path or ""):
            self.url = resolve_auth_url(database_url=url_or_path)
        else:
            self.url = resolve_auth_url(db_path=url_or_path or "data/auth.db")
        if self.url.startswith("sqlite:///"):
            path = self.url[len("sqlite:///"):]
            if path:
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        # pool_pre_ping keeps a managed-Postgres connection healthy across idle spin-downs
        self.engine = create_engine(self.url, future=True, pool_pre_ping=True)
        self.dialect = self.engine.dialect.name
        self._meta = MetaData()
        self.users = Table(
            "users", self._meta,
            Column("id", Integer, primary_key=True, autoincrement=True),
            Column("email", String(320), nullable=False),
            Column("password_hash", Text, nullable=False),
            Column("role", String(32), nullable=False, default="analyst"),
            Column("created_at", String(40), nullable=False),
            Column("security_question", Text, nullable=False, default=""),
            Column("security_answer_hash", Text, nullable=False, default=""),
            UniqueConstraint("email", name="uq_users_email"),
        )
        self.meta_kv = Table(
            "meta", self._meta,
            Column("key", String(64), primary_key=True),
            Column("value", Text, nullable=False),
        )
        self._init()

    def _init(self) -> None:
        self._meta.create_all(self.engine)
        # migration: add security-question columns to older stores if missing
        insp = inspect(self.engine)
        cols = {c["name"] for c in insp.get_columns("users")}
        with self.engine.begin() as con:
            if "security_question" not in cols:
                con.execute(text("ALTER TABLE users ADD COLUMN security_question TEXT "
                                 "NOT NULL DEFAULT ''"))
            if "security_answer_hash" not in cols:
                con.execute(text("ALTER TABLE users ADD COLUMN security_answer_hash TEXT "
                                 "NOT NULL DEFAULT ''"))

    def signing_secret(self, override: str = "") -> str:
        """Return a stable HMAC signing secret. Uses the configured override if set,
        else a persistent random secret stored in the DB (so tokens survive restarts)."""
        if override:
            return override
        with self.engine.begin() as con:
            row = con.execute(
                select(self.meta_kv.c.value).where(self.meta_kv.c.key == "auth_secret")
            ).fetchone()
            if row:
                return row[0]
            s = secrets.token_hex(32)
            try:
                con.execute(insert(self.meta_kv).values(key="auth_secret", value=s))
                return s
            except IntegrityError:
                # a concurrent worker inserted first; read theirs
                pass
        with self.engine.connect() as con:
            row = con.execute(
                select(self.meta_kv.c.value).where(self.meta_kv.c.key == "auth_secret")
            ).fetchone()
            return row[0] if row else s

    def count(self) -> int:
        with self.engine.connect() as con:
            return con.execute(select(func.count()).select_from(self.users)).scalar_one()

    def get_by_email(self, email: str) -> User | None:
        email = (email or "").strip().lower()
        with self.engine.connect() as con:
            row = con.execute(
                select(self.users).where(self.users.c.email == email)
            ).mappings().fetchone()
        return User(row["id"], row["email"], row["role"]) if row else None

    def create(self, email: str, password: str, role: str = "analyst",
               security_question: str = "", security_answer: str = "") -> User:
        email = (email or "").strip().lower()
        if not valid_email(email):
            raise ValueError("please enter a valid email address")
        if len(password or "") < 8:
            raise ValueError("password must be at least 8 characters")
        if not (security_question or "").strip() or not (security_answer or "").strip():
            raise ValueError("please choose a security question and answer (used to reset your password)")
        answer_hash = hash_password((security_answer or "").strip().lower())
        try:
            with self.engine.begin() as con:
                res = con.execute(insert(self.users).values(
                    email=email,
                    password_hash=hash_password(password),
                    role=role,
                    created_at=datetime.datetime.utcnow().isoformat(),
                    security_question=security_question.strip(),
                    security_answer_hash=answer_hash,
                ))
                new_id = res.inserted_primary_key[0]
        except IntegrityError:
            raise ValueError("that email is already registered")
        return User(new_id, email, role)

    def authenticate(self, email: str, password: str) -> User | None:
        email = (email or "").strip().lower()
        with self.engine.connect() as con:
            row = con.execute(
                select(self.users).where(self.users.c.email == email)
            ).mappings().fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        return User(row["id"], row["email"], row["role"])

    def security_question(self, email: str) -> str | None:
        """Return the user's security question, or None if no such account."""
        email = (email or "").strip().lower()
        with self.engine.connect() as con:
            row = con.execute(
                select(self.users.c.security_question).where(self.users.c.email == email)
            ).fetchone()
        return row[0] if row else None

    def reset_password(self, email: str, answer: str, new_password: str) -> bool:
        """Reset the password if the security answer is correct. Returns True on success."""
        email = (email or "").strip().lower()
        if len(new_password or "") < 8:
            raise ValueError("password must be at least 8 characters")
        with self.engine.begin() as con:
            row = con.execute(
                select(self.users.c.security_answer_hash).where(self.users.c.email == email)
            ).fetchone()
            if not row or not row[0]:
                return False
            if not verify_password((answer or "").strip().lower(), row[0]):
                return False
            con.execute(update(self.users).where(self.users.c.email == email)
                        .values(password_hash=hash_password(new_password)))
        return True

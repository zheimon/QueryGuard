# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Provision a Postgres database from the synthetic SQLite data and apply NATIVE
Postgres Row-Level Security (roles + CREATE POLICY). Used both to authenticate
the Postgres path and (via the generated SQL) in the docker-compose deploy.

Usage:
    python data/setup_postgres.py "postgresql+psycopg://postgres@127.0.0.1:5433" [sqlite_path]
"""

from __future__ import annotations

import sqlite3
import sys

import psycopg

TYPE = {"INTEGER": "INTEGER", "REAL": "DOUBLE PRECISION", "TEXT": "TEXT", "": "TEXT"}

RLS_SQL = """
-- native Postgres Row-Level Security (defense-in-depth at the database itself)
DROP ROLE IF EXISTS analyst_role;
DROP ROLE IF EXISTS support_role;
CREATE ROLE analyst_role;
CREATE ROLE support_role;
GRANT USAGE ON SCHEMA public TO analyst_role, support_role;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO analyst_role, support_role;

ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_analyst ON customers;
DROP POLICY IF EXISTS p_support ON customers;
CREATE POLICY p_analyst ON customers FOR SELECT TO analyst_role USING (true);
CREATE POLICY p_support ON customers FOR SELECT TO support_role
    USING (segment <> 'enterprise');
"""


def dsn(sqlalchemy_url: str, dbname: str) -> str:
    # postgresql+psycopg://user@host:port  ->  psycopg dsn
    base = sqlalchemy_url.replace("postgresql+psycopg://", "").replace("postgresql://", "")
    return f"postgresql://{base}/{dbname}"


def main(url: str, sqlite_path: str = "data/company.db"):
    # 1) create database
    with psycopg.connect(dsn(url, "postgres"), autocommit=True) as con:
        con.execute("DROP DATABASE IF EXISTS company")
        con.execute("CREATE DATABASE company")

    src = sqlite3.connect(sqlite_path)
    tables = [r[0] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]

    with psycopg.connect(dsn(url, "company")) as con:
        for t in tables:
            info = src.execute(f"PRAGMA table_info({t})").fetchall()   # (cid,name,type,..)
            coldefs = ", ".join(f'{c[1]} {TYPE.get(c[2].upper(), "TEXT")}' for c in info)
            con.execute(f"CREATE TABLE {t} ({coldefs})")
            rows = src.execute(f"SELECT * FROM {t}").fetchall()
            if rows:
                ph = ",".join(["%s"] * len(info))
                con.cursor().executemany(f"INSERT INTO {t} VALUES ({ph})", rows)
        con.execute(RLS_SQL)
        con.commit()
    src.close()
    print("postgres provisioned: schema + data + native RLS")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "data/company.db")

# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Generate a self-contained Postgres init script: schema + synthetic data + NATIVE
Row-Level Security. Mounted into the postgres container's /docker-entrypoint-initdb.d
so `docker compose up` provisions everything in one command.

    python data/gen_postgres_init.py        # writes db/postgres_init.sql
"""

from __future__ import annotations

import os
import sqlite3

SQLITE = os.path.join(os.path.dirname(__file__), "company.db")
OUT = os.path.join(os.path.dirname(__file__), "..", "db", "postgres_init.sql")
TYPE = {"INTEGER": "INTEGER", "REAL": "DOUBLE PRECISION", "TEXT": "TEXT", "": "TEXT"}

RLS = """
-- ---- native Postgres Row-Level Security (DB-enforced defense-in-depth) ----
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='analyst_role') THEN CREATE ROLE analyst_role; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='support_role') THEN CREATE ROLE support_role; END IF;
END $$;
GRANT USAGE ON SCHEMA public TO analyst_role, support_role;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO analyst_role, support_role;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_analyst ON customers;
DROP POLICY IF EXISTS p_support ON customers;
CREATE POLICY p_analyst ON customers FOR SELECT TO analyst_role USING (true);
CREATE POLICY p_support ON customers FOR SELECT TO support_role
    USING (segment <> 'enterprise');
"""


def _lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def main():
    src = sqlite3.connect(SQLITE)
    tables = [r[0] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    lines = ["-- Auto-generated. Schema + synthetic data + native RLS.", "BEGIN;"]
    for t in tables:
        info = src.execute(f"PRAGMA table_info({t})").fetchall()
        cols = [c[1] for c in info]
        coldefs = ", ".join(f"{c[1]} {TYPE.get(c[2].upper(), 'TEXT')}" for c in info)
        lines.append(f"\nCREATE TABLE {t} ({coldefs});")
        rows = src.execute(f"SELECT * FROM {t}").fetchall()
        collist = ", ".join(cols)
        for i in range(0, len(rows), 200):                  # batched multi-row inserts
            chunk = rows[i:i + 200]
            vals = ",\n".join("(" + ", ".join(_lit(v) for v in r) + ")" for r in chunk)
            lines.append(f"INSERT INTO {t} ({collist}) VALUES\n{vals};")
    lines.append(RLS)
    lines.append("COMMIT;")
    src.close()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {OUT} ({os.path.getsize(OUT)} bytes)")


if __name__ == "__main__":
    main()

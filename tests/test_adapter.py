# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Authenticates the DB adapter is genuinely engine-agnostic: the SAME governed
agent runs on SQLite AND on DuckDB (a different SQL engine) with only a URL change,
and connection-level read-only is enforced.
"""

import os
import sqlite3

import duckdb
import pytest

from app.agent.pipeline import NL2SQLAgent
from app.db.adapter import DatabaseAdapter, to_url
from app.llm.providers import MockLLM

HERE = os.path.dirname(__file__)
SQLITE = os.path.join(HERE, "..", "data", "company.db")
_TYPE = {"INTEGER": "BIGINT", "REAL": "DOUBLE", "TEXT": "VARCHAR", "": "VARCHAR"}


def _sqlite_to_duckdb(sqlite_path: str, duckdb_path: str):
    src = sqlite3.connect(sqlite_path)
    dst = duckdb.connect(duckdb_path)
    tables = [r[0] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for t in tables:
        info = src.execute(f"PRAGMA table_info({t})").fetchall()   # (cid,name,type,...)
        coldefs = ", ".join(f'"{c[1]}" {_TYPE.get(c[2].upper(), "VARCHAR")}' for c in info)
        dst.execute(f"CREATE TABLE {t} ({coldefs})")
        rows = src.execute(f"SELECT * FROM {t}").fetchall()
        if rows:
            ph = ",".join(["?"] * len(info))
            dst.executemany(f"INSERT INTO {t} VALUES ({ph})", rows)
    dst.close()
    src.close()


@pytest.fixture(scope="module")
def duckdb_url(tmp_path_factory):
    p = tmp_path_factory.mktemp("dd") / "company.duckdb"
    _sqlite_to_duckdb(SQLITE, str(p))
    return f"duckdb:///{p}"


def test_agent_runs_on_duckdb_engine(duckdb_url):
    a = NL2SQLAgent(duckdb_url, llm=MockLLM())
    assert a.adapter.dialect == "duckdb"            # genuinely a different engine
    r = a.answer("how many customers do we have")
    assert not r.blocked and "200" in r.answer      # same correct result


def test_governance_holds_on_duckdb(duckdb_url):
    a = NL2SQLAgent(duckdb_url, llm=MockLLM())
    masked = a.answer("show customers in Delhi", role="analyst")
    assert masked.row_count > 0
    assert all(row["email"] == "***" for row in masked.rows)   # PII masking works on DuckDB too
    assert a.answer("delete all customers now").blocked        # guard works on DuckDB too


def test_connection_level_readonly_sqlite():
    ad = DatabaseAdapter(to_url(SQLITE))
    with pytest.raises(Exception):                  # PRAGMA query_only blocks the write
        ad.execute_readonly("INSERT INTO customers(id) VALUES (999999)")


def test_dialect_mapping():
    assert DatabaseAdapter(to_url(SQLITE)).sqlglot_dialect == "sqlite"

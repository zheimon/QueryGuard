# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Row-level security: per-role filters are enforced at the SQL level, on every
engine. 'support' cannot see enterprise customers; 'analyst'/'admin' see all rows.
"""

import os
import sqlite3

import pytest

from app.agent.pipeline import NL2SQLAgent
from app.governance.rls import RowLevelSecurity
from app.llm.providers import MockLLM
from tests.test_adapter import SQLITE, _sqlite_to_duckdb


def _non_enterprise_count() -> int:
    return sqlite3.connect(SQLITE).execute(
        "SELECT COUNT(*) FROM customers WHERE segment <> 'enterprise'").fetchone()[0]


def test_rls_unit_rewrite():
    r = RowLevelSecurity()
    restricted = r.apply("SELECT COUNT(*) FROM customers", "support")
    assert "enterprise" in restricted.lower()                 # filter injected
    # a role with no policy is untouched
    assert r.apply("SELECT COUNT(*) FROM customers", "analyst") == "SELECT COUNT(*) FROM customers"


def test_rls_filters_by_role_sqlite():
    a = NL2SQLAgent(SQLITE, llm=MockLLM())
    total = a.answer("how many customers do we have", role="analyst")
    restricted = a.answer("how many customers do we have", role="support")
    ne = _non_enterprise_count()
    assert ne < 200
    assert "200" in total.answer                              # analyst: all rows
    assert str(ne) in restricted.answer                       # support: filtered rows
    assert "segment" in restricted.sql.lower()                # filter visible in executed SQL
    assert "segment" not in total.sql.lower()                 # analyst unfiltered


@pytest.fixture(scope="module")
def duckdb_url(tmp_path_factory):
    p = tmp_path_factory.mktemp("dd_rls") / "c.duckdb"
    _sqlite_to_duckdb(SQLITE, str(p))
    return f"duckdb:///{p}"


def test_rls_holds_on_duckdb(duckdb_url):
    a = NL2SQLAgent(duckdb_url, llm=MockLLM())
    total = a.answer("how many customers do we have", role="analyst")
    restricted = a.answer("how many customers do we have", role="support")
    ne = _non_enterprise_count()
    assert "200" in total.answer
    assert str(ne) in restricted.answer                       # same RLS guarantee on DuckDB

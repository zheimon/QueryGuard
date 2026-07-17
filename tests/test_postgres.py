# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Authenticates the app against a REAL Postgres, when one is reachable. Auto-skips
where Postgres isn't available (e.g. CI), so the suite stays green everywhere.

Point at your DB with TEST_PG_URL, e.g.
    TEST_PG_URL=postgresql+psycopg2://postgres@127.0.0.1:5433/company
"""

import os

import pytest
from sqlalchemy import create_engine

from app.agent.pipeline import NL2SQLAgent
from app.llm.providers import MockLLM

PG_URL = os.environ.get(
    "TEST_PG_URL", "postgresql+psycopg2://postgres@127.0.0.1:5433/company")


def _pg_available() -> bool:
    try:
        create_engine(PG_URL).connect().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _pg_available(), reason="no Postgres reachable")


def test_agent_runs_on_real_postgres():
    a = NL2SQLAgent(PG_URL, llm=MockLLM())
    assert a.adapter.dialect == "postgresql"
    assert "200" in a.answer("how many customers", role="analyst").answer


def test_governance_and_rls_on_postgres():
    a = NL2SQLAgent(PG_URL, llm=MockLLM())
    assert "132" in a.answer("how many customers", role="support").answer   # app-layer RLS
    assert a.answer("delete all customers now").blocked                     # guard
    assert a.answer("show customers in Delhi", role="analyst").rows[0]["email"] == "***"  # PII


def test_self_repair_on_postgres():
    a = NL2SQLAgent(PG_URL, llm=MockLLM())
    r = a.answer("what is the average order value")   # AVG(amount) -> error -> repaired
    assert not r.blocked and "avg_value" in r.answer and r.attempts == 2

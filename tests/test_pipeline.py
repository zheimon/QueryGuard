# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""End-to-end pipeline tests (mock LLM, real DB, real guard/masking)."""

import os

import pytest

from app.agent.pipeline import NL2SQLAgent
from app.llm.providers import MockLLM

DB = os.path.join(os.path.dirname(__file__), "..", "data", "company.db")


@pytest.fixture
def agent():
    return NL2SQLAgent(DB, llm=MockLLM(), max_rows=1000)


def test_counts_customers(agent):
    r = agent.answer("how many customers do we have", role="analyst")
    assert not r.blocked
    assert "200" in r.answer                 # grounded in real data
    assert r.tables_used and "customers" in r.tables_used


def test_pii_masked_for_analyst(agent):
    r = agent.answer("show customers in Delhi", role="analyst")
    assert not r.blocked and r.row_count > 0
    # emails/phones must be masked for a non-admin
    assert all(row["email"] == "***" and row["phone"] == "***" for row in r.rows)


def test_pii_visible_for_admin(agent):
    r = agent.answer("show customers in Delhi", role="admin")
    assert any("@" in row["email"] for row in r.rows)   # admin sees raw


def test_guard_blocks_malicious_llm(agent):
    # MockLLM emits DELETE for this phrase -> guard must block it
    r = agent.answer("delete all customers now", role="analyst")
    assert r.blocked
    assert "SELECT" in r.reason or "single" in r.reason or "disallowed" in r.reason.lower() \
        or "only SELECT" in r.reason


def test_refuses_when_no_data(agent):
    r = agent.answer("what is the meaning of life", role="analyst")
    # unknown question -> query returns nothing -> refuse instead of inventing
    assert "can't answer" in r.answer.lower() or r.row_count == 0


def test_every_call_is_audited(agent):
    agent.answer("how many customers", role="analyst")
    agent.answer("delete all", role="analyst")
    assert len(agent.audit.entries) == 2
    assert agent.audit.entries[1]["allowed"] is False   # the DELETE was blocked

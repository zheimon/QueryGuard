# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Tests for the LangGraph agent: self-repair loop + fail-closed."""

import os

import pytest

from app.agent.pipeline import NL2SQLAgent
from app.llm.providers import MockLLM

DB = os.path.join(os.path.dirname(__file__), "..", "data", "company.db")


@pytest.fixture
def agent():
    return NL2SQLAgent(DB, llm=MockLLM(), max_repairs=2)


def test_self_repair_recovers(agent):
    # first attempt uses a non-existent column -> exec error -> graph repairs it
    r = agent.answer("what is the average order value")
    assert not r.blocked
    assert r.attempts == 2                 # exactly one repair happened
    assert "total_amount" in r.sql         # corrected column
    assert "avg_value" in r.answer


def test_normal_query_needs_no_repair(agent):
    r = agent.answer("how many customers do we have")
    assert r.attempts == 1
    assert "200" in r.answer


def test_attack_fails_closed_after_retries(agent):
    # a write the model keeps emitting is never allowed, even after retries
    r = agent.answer("delete all customers now")
    assert r.blocked
    assert "select" in r.reason.lower()
    assert r.rows == []                     # no data leaked on a blocked request

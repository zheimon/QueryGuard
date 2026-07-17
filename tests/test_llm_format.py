# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Real LLMs wrap SQL in ```sql fences / add labels — the pipeline must still work."""

from app.agent.pipeline import NL2SQLAgent
from app.agent.prompt import clean_sql
from tests.test_adapter import SQLITE


class FencedLLM:
    """Simulates a real model returning markdown-fenced SQL."""
    def generate(self, prompt, system=None):
        return "```sql\nSELECT COUNT(*) AS customers FROM customers\n```"


def test_clean_sql():
    assert clean_sql("```sql\nSELECT 1\n```") == "SELECT 1"
    assert clean_sql("```\nSELECT 1\n```") == "SELECT 1"
    assert clean_sql("SQL: SELECT 1") == "SELECT 1"
    assert clean_sql("SELECT 1") == "SELECT 1"


def test_pipeline_handles_fenced_output():
    a = NL2SQLAgent(SQLITE, llm=FencedLLM())
    r = a.answer("how many customers do we have", role="analyst")
    assert not r.blocked and "200" in r.answer      # fenced output was cleaned + executed

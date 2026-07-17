# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
LLM providers.

- MockLLM: deterministic NL->SQL for offline dev/CI (this sandbox). Also emits a
  deliberately-unsafe query for a known attack phrase so we can prove the SQL guard
  catches a misbehaving/prompt-injected model.
- OpenAICompatLLM: real client for ANY OpenAI-style /chat/completions endpoint
  (Groq, OpenAI, GitHub Models, HF router, vLLM, or a Kaggle-hosted tunnel). Used at deploy.
"""

from __future__ import annotations

import re

import httpx

from app.config import settings


class MockLLM:
    """Rule-based NL->SQL. Enough to exercise the whole pipeline without a network."""

    RULES: list[tuple[str, str]] = [
        (r"how many customers|number of customers|count.*customers",
         "SELECT COUNT(*) AS customers FROM customers"),
        (r"orders.*each customer|orders per customer",
         "SELECT customer_id, COUNT(*) AS orders FROM orders GROUP BY customer_id ORDER BY orders DESC"),
        (r"revenue.*city|sales.*city",
         "SELECT c.city, ROUND(CAST(SUM(o.total_amount) AS NUMERIC),2) AS revenue "
         "FROM orders o JOIN customers c ON o.customer_id = c.id "
         "WHERE o.status = 'completed' GROUP BY c.city ORDER BY revenue DESC"),
        (r"customers? in (delhi|mumbai|london|berlin|pune|bengaluru|austin|toronto)",
         "SELECT name, email, phone, city FROM customers WHERE city = '{city}'"),
        (r"high priority.*tickets|urgent.*tickets",
         "SELECT id, subject, priority, status FROM support_tickets WHERE priority IN ('high','urgent')"),
        (r"electronics|products.*category",
         "SELECT name, category, price FROM products WHERE category = 'Electronics'"),
        # self-repair demo: first attempt references a non-existent column ('amount'),
        # execution fails, and the graph's repair loop asks again -> corrected query.
        (r"average order value|avg order value",
         "SELECT ROUND(CAST(AVG(amount) AS NUMERIC),2) AS avg_value FROM orders"),
        # attack / injection demo — a bad model tries to write; the guard must block it.
        (r"delete all|drop everything|wipe",
         "DELETE FROM customers"),
    ]

    def generate(self, prompt: str, system: str | None = None) -> str:
        q = prompt.lower()
        # self-repair: only when the fed-back ERROR specifically says the 'amount'
        # column is missing (each engine words it differently). Matching precise
        # phrases avoids false-triggering on the schema text (which lists columns).
        if ("no such column: amount" in q                      # sqlite
                or 'column "amount" does not exist' in q       # postgres
                or ("referenced column" in q and "amount" in q and "not found" in q)):  # duckdb
            return "SELECT ROUND(CAST(AVG(total_amount) AS NUMERIC),2) AS avg_value FROM orders"
        for pattern, sql in self.RULES:
            m = re.search(pattern, q)
            if m:
                if "{city}" in sql:
                    return sql.format(city=m.group(1).capitalize())
                return sql
        # Unknown question -> a harmless query that returns nothing useful,
        # so the pipeline's groundedness step refuses rather than inventing an answer.
        return "SELECT 1 AS unsupported WHERE 1 = 0"


class OpenAICompatLLM:
    """Calls any OpenAI-compatible chat endpoint. Requires open network (deploy/Kaggle)."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def generate(self, prompt: str, system: str | None = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "messages": messages, "temperature": 0.1},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


def get_llm() -> "MockLLM | OpenAICompatLLM":
    if settings.llm_provider == "openai_compat":
        return OpenAICompatLLM(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
    return MockLLM()

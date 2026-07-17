# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Row-Level Security (RLS).

Per-role row filters are injected into EVERY query by rewriting the SQL: each
governed table `T` is replaced with `(SELECT * FROM T WHERE <policy>) AS T`.
Because it rewrites the query itself (not the prompt), the restriction holds no
matter what SQL the LLM produced — the same guarantee Postgres RLS gives, applied
uniformly across engines (SQLite, DuckDB, Postgres, …).

Policies are trusted server-side config, never user/LLM input, so no injection.
Roles with no policy (e.g. admin) see all rows; column-level PII masking is applied
separately downstream.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

# role -> { table -> boolean SQL predicate over that table's columns }
POLICIES: dict[str, dict[str, str]] = {
    "support": {"customers": "segment <> 'enterprise'"},   # support can't see enterprise accounts
}


class RowLevelSecurity:
    def __init__(self, policies: dict[str, dict[str, str]] | None = None):
        self.policies = POLICIES if policies is None else policies

    def policy_for(self, role: str) -> dict[str, str]:
        return self.policies.get(role, {})

    def apply(self, sql: str, role: str, dialect: str = "sqlite") -> str:
        pol = self.policy_for(role)
        if not pol:
            return sql
        expr = sqlglot.parse_one(sql, read=dialect)
        cte_aliases = {c.alias.lower() for c in expr.find_all(exp.CTE) if c.alias}
        for tbl in list(expr.find_all(exp.Table)):
            name = (tbl.name or "").lower()
            if name in cte_aliases or name not in pol:
                continue
            alias = tbl.alias or tbl.name
            inner = sqlglot.parse_one(
                f"SELECT * FROM {tbl.name} WHERE {pol[name]}", read=dialect)
            sub = exp.Subquery(this=inner, alias=exp.TableAlias(this=exp.to_identifier(alias)))
            tbl.replace(sub)
        return expr.sql(dialect=dialect)

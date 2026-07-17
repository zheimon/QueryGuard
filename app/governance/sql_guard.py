# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
SQL governance guard — the security core.

Every SQL statement (whether written by the LLM or a user) must pass this guard
BEFORE it touches the database. It enforces, using a real SQL parser (sqlglot)
rather than fragile regex:

  1. It parses (reject garbage).
  2. Exactly ONE statement (blocks stacked-query injection: `...; DROP TABLE x`).
  3. Read-only: SELECT only — no INSERT/UPDATE/DELETE/DDL/PRAGMA/ATTACH/etc.
  4. Only allow-listed tables (blocks `sqlite_master`, unknown tables).
  5. A row cap is always enforced (blocks unbounded data dumps).

Fail closed: anything not provably safe is rejected with a reason.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

DEFAULT_MAX_ROWS = 1000

# Any of these appearing anywhere in the tree means the query is not read-only.
_WRITE_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter,
    exp.Command,      # PRAGMA, ATTACH, VACUUM, etc.
    exp.Set, exp.Transaction, exp.Into,
)


@dataclass
class GuardResult:
    ok: bool
    reason: str = ""
    safe_sql: str = ""


class SQLGuard:
    def __init__(self, allowed_tables, max_rows: int = DEFAULT_MAX_ROWS, dialect: str = "sqlite"):
        self.allowed = {t.lower() for t in allowed_tables}
        self.max_rows = max_rows
        self.dialect = dialect

    def check(self, sql: str) -> GuardResult:
        sql = (sql or "").strip().rstrip(";").strip()
        if not sql:
            return GuardResult(False, "empty query")

        try:
            statements = [s for s in sqlglot.parse(sql, read=self.dialect) if s is not None]
        except Exception as e:  # unparseable
            return GuardResult(False, f"unparseable SQL: {e}")

        if len(statements) != 1:
            return GuardResult(False, "only a single statement is allowed")

        expr = statements[0]

        # 1) top-level must be a read
        if not isinstance(expr, (exp.Select, exp.Union, exp.Subquery)):
            return GuardResult(False, f"only SELECT queries are allowed (got {type(expr).__name__})")

        # 2) no write/DDL/command anywhere (covers subqueries + CTE bodies)
        for node_type in _WRITE_NODES:
            if next(expr.find_all(node_type), None) is not None:
                return GuardResult(False, f"disallowed operation: {node_type.__name__}")

        # 3) every referenced table must be allow-listed (CTE aliases excluded)
        cte_aliases = {c.alias.lower() for c in expr.find_all(exp.CTE) if c.alias}
        for tbl in expr.find_all(exp.Table):
            name = (tbl.name or "").lower()
            if name in cte_aliases:
                continue
            if name not in self.allowed:
                return GuardResult(False, f"access to table '{tbl.name}' is not allowed")

        # 4) enforce a row cap
        safe = self._enforce_limit(expr)
        return GuardResult(True, "ok", safe.sql(dialect=self.dialect))

    def _enforce_limit(self, expr):
        if isinstance(expr, exp.Select):
            lim = expr.args.get("limit")
            current = None
            if lim is not None:
                try:
                    current = int(lim.expression.name)
                except Exception:
                    current = None
            if current is None or current > self.max_rows:
                return expr.limit(self.max_rows)
            return expr
        # Union / other reads: wrap in a capped outer select
        return exp.select("*").from_(expr.subquery("_capped")).limit(self.max_rows)

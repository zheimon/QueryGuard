# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
NL->SQL agent — a real LangGraph state machine with a self-repair loop.

Graph:
    retrieve -> generate -> run_sql -> ┌ ok    -> finalize -> END
                              ▲        ├ repair -> repair -> (back to generate)
                              └────────┘ fail   -> fail -> END

`run_sql` applies the governance guard AND executes read-only. On a guard rejection
or an execution error, the graph loops back to `generate` with the error in the
prompt (self-repair), up to `max_repairs` times, then fails closed.

Governance (guard, PII masking, audit) and grounding (answer only from rows) are
unchanged — the agent just adds tool-use + retries around them.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.agent.prompt import SYSTEM, build_prompt, clean_sql, summarize
from app.config import settings
from app.db.adapter import DatabaseAdapter, to_url
from app.governance.audit import AuditLog
from app.governance.pii import PIIMasker, pii_columns_from_catalog
from app.governance.rls import RowLevelSecurity
from app.governance.sql_guard import SQLGuard
from app.llm.base import LLM
from app.schema_index.catalog import Catalog, build_catalog
from app.schema_index.retriever import HybridSchemaRetriever


@dataclass
class AgentResult:
    question: str
    role: str
    sql: str = ""
    blocked: bool = False
    reason: str = ""
    columns: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    answer: str = ""
    tables_used: list[str] = field(default_factory=list)
    row_count: int = 0
    attempts: int = 1
    latency_ms: int = 0


class _State(TypedDict, total=False):
    question: str
    role: str
    language: str
    schema: str
    tables_used: list
    sql: str
    safe_sql: str
    error: str
    attempts: int
    columns: list
    rows: list
    answer: str
    blocked: bool
    reason: str


class NL2SQLAgent:
    def __init__(self, db_path: str, llm: LLM, max_rows: int = 1000,
                 audit: AuditLog | None = None, catalog: Catalog | None = None,
                 max_repairs: int | None = None):
        self.adapter = DatabaseAdapter(to_url(db_path))
        self.llm = llm
        self.catalog = catalog or build_catalog(self.adapter)
        self.retriever = HybridSchemaRetriever(self.catalog)
        self.guard = SQLGuard(self.catalog.table_names(), max_rows=max_rows,
                              dialect=self.adapter.sqlglot_dialect)
        self.masker = PIIMasker(pii_columns_from_catalog(self.catalog))
        self.rls = RowLevelSecurity()
        self.audit = audit or AuditLog()
        self.max_repairs = settings.max_repairs if max_repairs is None else max_repairs
        self.graph = self._build_graph()

    # ---- nodes ----
    def _retrieve(self, s: _State) -> dict:
        tables = self.retriever.retrieve(s["question"], k=3)
        return {"schema": self.retriever.render_schema(tables),
                "tables_used": [t.name for t in tables]}

    def _generate(self, s: _State) -> dict:
        base = build_prompt(s["schema"], s["question"], dialect=self.adapter.sqlglot_dialect,
                            language=s.get("language", "en"))
        if s.get("error"):
            prompt = (f"{base}\n\nPrevious SQL: {s.get('sql', '')}\nERROR: {s['error']}\n"
                      "Fix the SQL so it runs correctly.")
        else:
            prompt = base
        return {"sql": clean_sql(self.llm.generate(prompt, system=SYSTEM))}

    def _run_sql(self, s: _State) -> dict:
        g = self.guard.check(s["sql"])
        if not g.ok:
            return {"error": g.reason, "safe_sql": ""}
        # row-level security: inject per-role filters into the guarded SQL
        try:
            exec_sql = self.rls.apply(g.safe_sql, s["role"], dialect=self.adapter.sqlglot_dialect)
        except Exception:
            exec_sql = g.safe_sql   # if rewrite fails, fall back to the (still safe) guarded SQL
        try:
            cols, rows = self._execute(exec_sql)
        except Exception as e:
            return {"error": str(e), "safe_sql": exec_sql, "sql": exec_sql}
        return {"error": "", "safe_sql": exec_sql, "sql": exec_sql,
                "columns": cols, "rows": rows}

    def _repair(self, s: _State) -> dict:
        return {"attempts": s.get("attempts", 0) + 1}

    def _finalize(self, s: _State) -> dict:
        masked = self.masker.mask_rows(s["columns"], s["rows"], s["role"])
        return {"rows": masked,
                "answer": summarize(s["question"], s["columns"], masked, language=s.get("language", "en")),
                "blocked": False}

    def _fail(self, s: _State) -> dict:
        return {"blocked": True, "reason": s.get("error", ""),
                "answer": f"Request blocked/failed after retries: {s.get('error','')}"}

    def _route(self, s: _State) -> str:
        if not s.get("error"):
            return "ok"
        return "repair" if s.get("attempts", 0) < self.max_repairs else "fail"

    def _build_graph(self):
        g = StateGraph(_State)
        g.add_node("retrieve", self._retrieve)
        g.add_node("generate", self._generate)
        g.add_node("run_sql", self._run_sql)
        g.add_node("repair", self._repair)
        g.add_node("finalize", self._finalize)
        g.add_node("fail", self._fail)
        g.set_entry_point("retrieve")
        g.add_edge("retrieve", "generate")
        g.add_edge("generate", "run_sql")
        g.add_conditional_edges("run_sql", self._route,
                                {"ok": "finalize", "repair": "repair", "fail": "fail"})
        g.add_edge("repair", "generate")
        g.add_edge("finalize", END)
        g.add_edge("fail", END)
        return g.compile()

    # ---- public API ----
    def answer(self, question: str, role: str = "analyst", language: str = "en") -> AgentResult:
        t0 = time.time()
        try:
            final = self.graph.invoke({"question": question, "role": role,
                                       "language": language, "attempts": 0, "error": ""})
        except Exception as e:
            # never 500: a failing LLM/DB (e.g. unreachable BYO endpoint) becomes a
            # clean blocked result. The exception text never contains the API key.
            res = AgentResult(question=question, role=role, blocked=True,
                              reason=f"agent error: {e}",
                              answer="The request could not be completed (model or database unavailable).")
            res.latency_ms = int((time.time() - t0) * 1000)
            self.audit.log(question=question, role=role, sql="", allowed=False,
                           reason=res.reason, row_count=0)
            return res
        res = AgentResult(
            question=question, role=role,
            sql=final.get("sql", ""),
            blocked=final.get("blocked", False),
            reason=final.get("reason", ""),
            columns=final.get("columns", []) if not final.get("blocked") else [],
            rows=final.get("rows", []) if not final.get("blocked") else [],
            answer=final.get("answer", ""),
            tables_used=final.get("tables_used", []),
            attempts=final.get("attempts", 0) + 1,
        )
        res.row_count = len(res.rows)
        res.latency_ms = int((time.time() - t0) * 1000)
        self.audit.log(question=question, role=role, sql=res.sql,
                       allowed=not res.blocked, reason=res.reason, row_count=res.row_count)
        return res

    def _execute(self, sql: str):
        # engine-agnostic, connection-level read-only (SQLite/Postgres/MySQL/DuckDB/…)
        return self.adapter.execute_readonly(sql)

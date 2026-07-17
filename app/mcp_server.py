# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
MCP server — exposes QueryGuard as composable tools over the Model Context Protocol.

Any MCP client (Claude Desktop, IDEs, other agents) can call:
  - ask(question, role):   governed, grounded NL->SQL answer (guard + PII masking applied)
  - get_schema():          the catalog (tables, columns, PII flags)

This makes the governed data agent reusable by any agent without custom glue — the
same guardrails (read-only, allow-list, PII masking, grounding) apply on every call.

Run (stdio transport):   python -m app.mcp_server
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from app.agent.pipeline import NL2SQLAgent
from app.config import settings
from app.llm.providers import get_llm

mcp = FastMCP("queryguard")
_agent = NL2SQLAgent(settings.db_path, llm=get_llm(), max_rows=settings.max_rows)


@mcp.tool()
def ask(question: str, role: str = "analyst") -> dict:
    """Ask the company database in natural language. Returns a governed, grounded
    answer: PII is masked for non-admin roles, writes/injection are blocked, and
    the answer is derived only from real query results (no hallucination)."""
    r = _agent.answer(question, role=role)
    return {
        "answer": r.answer,
        "sql": r.sql,
        "blocked": r.blocked,
        "reason": r.reason,
        "columns": r.columns,
        "rows": r.rows,
        "tables_used": r.tables_used,
        "row_count": r.row_count,
        "attempts": r.attempts,
    }


@mcp.tool()
def get_schema() -> dict:
    """Return the database catalog: tables, their columns, and which columns are PII."""
    return {"tables": [
        {"name": t.name, "columns": t.column_names(), "pii": t.pii_columns()}
        for t in _agent.catalog.tables
    ]}


if __name__ == "__main__":
    mcp.run()

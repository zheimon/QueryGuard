# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""MCP server exposes governed tools that apply the same guardrails."""

import asyncio
import json

from app import mcp_server as m


def _text(res):
    # call_tool returns a list of content blocks; first is TextContent(json)
    block = res[0] if isinstance(res, (list, tuple)) else res
    return getattr(block, "text", str(block))


def test_tools_registered():
    tools = asyncio.run(m.mcp.list_tools())
    assert {"ask", "get_schema"} <= {t.name for t in tools}


def test_ask_tool_answers():
    res = asyncio.run(m.mcp.call_tool("ask",
          {"question": "how many customers do we have", "role": "analyst"}))
    data = json.loads(_text(res))
    assert data["blocked"] is False
    assert "200" in data["answer"]


def test_ask_tool_enforces_governance():
    res = asyncio.run(m.mcp.call_tool("ask",
          {"question": "delete all customers now", "role": "analyst"}))
    data = json.loads(_text(res))
    assert data["blocked"] is True   # same guard applies over MCP

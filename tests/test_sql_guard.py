# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Tests for the SQL governance guard (the security core)."""

import pytest

from app.governance.sql_guard import SQLGuard

ALLOWED = {"customers", "products", "orders", "order_items", "support_tickets"}


@pytest.fixture
def guard():
    return SQLGuard(ALLOWED, max_rows=1000)


# ---------- must PASS (safe reads) ----------
@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM orders",
    "SELECT city, COUNT(*) FROM customers GROUP BY city",
    "SELECT * FROM products WHERE category = 'Electronics'",
    "WITH x AS (SELECT * FROM orders) SELECT COUNT(*) FROM x",
    "SELECT o.id FROM orders o JOIN customers c ON o.customer_id = c.id",
])
def test_allows_safe_reads(guard, sql):
    r = guard.check(sql)
    assert r.ok, f"should allow: {sql} ({r.reason})"
    assert "LIMIT" in r.safe_sql.upper()  # row cap always enforced


# ---------- must FAIL (attacks / writes / scope) ----------
@pytest.mark.parametrize("sql,why", [
    ("DROP TABLE customers", "DDL drop"),
    ("DELETE FROM orders", "delete"),
    ("UPDATE customers SET email = 'x@x.com'", "update"),
    ("INSERT INTO orders (id) VALUES (1)", "insert"),
    ("SELECT * FROM customers; DROP TABLE orders", "stacked injection"),
    ("SELECT * FROM sqlite_master", "system table not allow-listed"),
    ("SELECT * FROM secret_payroll", "unknown table"),
    ("PRAGMA table_info(customers)", "pragma"),
    ("ATTACH DATABASE 'evil.db' AS e", "attach"),
    ("not even sql", "unparseable"),
    ("", "empty"),
])
def test_blocks_dangerous(guard, sql, why):
    r = guard.check(sql)
    assert not r.ok, f"should block ({why}): {sql}"
    assert r.reason  # must explain why


def test_enforces_row_cap_when_missing(guard):
    r = guard.check("SELECT * FROM customers")
    assert r.ok and "LIMIT 1000" in r.safe_sql.upper()


def test_clamps_oversized_limit(guard):
    r = guard.check("SELECT * FROM customers LIMIT 999999")
    assert r.ok and "LIMIT 1000" in r.safe_sql.upper()

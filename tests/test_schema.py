# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Tests for Phase 1 (DB) + Phase 2 (schema catalog & retrieval)."""

import os
import sqlite3

import pytest

from app.schema_index.catalog import load_catalog
from app.schema_index.retriever import BM25SchemaRetriever

DB = os.path.join(os.path.dirname(__file__), "..", "data", "company.db")


@pytest.fixture(scope="module")
def catalog():
    assert os.path.exists(DB), "run `python data/seed_db.py` first"
    return load_catalog(DB)


def test_all_tables_present(catalog):
    assert set(catalog.table_names()) == {
        "customers", "products", "orders", "order_items", "support_tickets"
    }


def test_pii_columns_flagged(catalog):
    assert set(catalog.get("customers").pii_columns()) == {"email", "phone"}
    # non-PII tables expose nothing sensitive
    assert catalog.get("orders").pii_columns() == []


def test_db_has_data():
    con = sqlite3.connect(DB)
    assert con.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 200
    assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 900
    con.close()


@pytest.mark.parametrize("question,expected", [
    ("how many orders did each customer place", "orders"),
    ("which products are in the Electronics category", "products"),
    ("list high priority support tickets", "support_tickets"),
])
def test_retrieval_selects_relevant_table(catalog, question, expected):
    r = BM25SchemaRetriever(catalog)
    tables = [t.name for t in r.retrieve(question, k=2)]
    assert expected in tables


def test_retrieval_never_returns_empty(catalog):
    r = BM25SchemaRetriever(catalog)
    # even gibberish must fall back to *some* grounding, never an empty schema
    assert len(r.retrieve("xyzzy qwerty", k=2)) > 0

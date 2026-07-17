# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Tests for hybrid (sparse+dense) schema retrieval."""

import os

import pytest

from app.schema_index.catalog import Catalog, load_catalog
from app.schema_index.embeddings import HashingEmbedder
from app.schema_index.retriever import BM25SchemaRetriever, HybridSchemaRetriever

DB = os.path.join(os.path.dirname(__file__), "..", "data", "company.db")


@pytest.fixture
def retriever():
    # pin the offline embedder so the test is deterministic and network-free
    return HybridSchemaRetriever(load_catalog(DB), embedder=HashingEmbedder())


@pytest.mark.parametrize("question,expected", [
    ("high priority support tickets", "support_tickets"),
    ("which products are electronics", "products"),
    ("how many orders", "orders"),
])
def test_hybrid_top_table(retriever, question, expected):
    assert retriever.retrieve(question, k=1)[0].name == expected


def test_hybrid_reports_embedder(retriever):
    assert retriever.embedder.name  # exposes which backend is active


def test_empty_catalog_does_not_crash():
    """An empty database (no tables) must not crash retriever construction."""
    empty = Catalog(tables=[])
    assert BM25SchemaRetriever(empty).retrieve("anything") == []
    assert HybridSchemaRetriever(empty, embedder=HashingEmbedder()).retrieve("anything") == []

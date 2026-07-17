# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Schema retriever (RAG grounding for SQL generation).

Given a natural-language question, select the most relevant tables so the
SQL-generation prompt is grounded on the *right* subset of the schema — this is
what lets the approach scale to databases with hundreds of tables instead of
dumping the whole schema (and it reduces hallucinated table/column names).

Backend is pluggable. Default = BM25 (lexical, offline, no model download, small
deploy footprint). An embedding backend can be swapped in without changing callers.
"""

from __future__ import annotations

import re
from typing import Protocol

import math

from rank_bm25 import BM25Okapi

from app.schema_index.catalog import Catalog, Table
from app.schema_index.embeddings import Embedder, get_embedder


def _tokenize(text: str) -> list[str]:
    # split camel/snake and lowercase: "order_items" -> ["order","items"]
    text = re.sub(r"[_\W]+", " ", text)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return [t for t in text.lower().split() if t]


class SchemaRetriever(Protocol):
    def retrieve(self, question: str, k: int = 3) -> list[Table]: ...


class BM25SchemaRetriever:
    """Lexical schema retrieval over the catalog's tables."""

    def __init__(self, catalog: Catalog):
        self.catalog = catalog
        self._tables = catalog.tables
        corpus = [_tokenize(t.searchable_text()) for t in self._tables]
        self._bm25 = BM25Okapi(corpus) if corpus else None   # empty DB -> no index (guarded below)

    def retrieve(self, question: str, k: int = 3) -> list[Table]:
        if not self._tables or self._bm25 is None:
            return []
        scores = self._bm25.get_scores(_tokenize(question))
        ranked = sorted(zip(self._tables, scores), key=lambda x: x[1], reverse=True)
        top = [t for t, s in ranked[:k] if s > 0]
        # Fallback: if nothing matched lexically, return the k largest tables
        # so generation still has grounding rather than an empty schema.
        return top or [t for t, _ in ranked[:k]]

    def render_schema(self, tables: list[Table]) -> str:
        """Render selected tables' DDL for injection into the SQL prompt."""
        return "\n\n".join(t.render_ddl() for t in tables)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _minmax(scores: list[float]) -> list[float]:
    lo, hi = min(scores), max(scores)
    if hi - lo < 1e-12:
        return [0.0 for _ in scores]
    return [(s - lo) / (hi - lo) for s in scores]


class HybridSchemaRetriever:
    """
    Hybrid retrieval = sparse (BM25) + dense (embeddings), score-fused.
    The dense backend is neural embeddings at deploy, hashing-vector offline.
    """

    def __init__(self, catalog: Catalog, embedder: Embedder | None = None, alpha: float = 0.5):
        self.catalog = catalog
        self.tables = catalog.tables
        self.alpha = alpha  # weight on sparse; (1-alpha) on dense
        corpus = [_tokenize(t.searchable_text()) for t in self.tables]
        self._bm25 = BM25Okapi(corpus) if corpus else None   # empty DB -> no index (guarded below)
        self.embedder = embedder or get_embedder()
        self._table_vecs = self.embedder.embed([t.searchable_text() for t in self.tables]) if self.tables else []

    def retrieve(self, question: str, k: int = 3) -> list[Table]:
        if not self.tables or self._bm25 is None:
            return []
        sparse = _minmax(list(self._bm25.get_scores(_tokenize(question))))
        qv = self.embedder.embed([question])[0]
        dense = _minmax([_cosine(qv, tv) for tv in self._table_vecs])
        fused = [self.alpha * s + (1 - self.alpha) * d for s, d in zip(sparse, dense)]
        ranked = sorted(zip(self.tables, fused), key=lambda x: x[1], reverse=True)
        return [t for t, _ in ranked[:k]]

    def render_schema(self, tables: list[Table]) -> str:
        return "\n\n".join(t.render_ddl() for t in tables)

# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Embedding backends for dense retrieval.

- FastEmbedEmbedder: REAL neural embeddings (BAAI/bge-small via ONNX). Used at
  deploy, where the model can be downloaded. Semantic.
- HashingEmbedder: a deterministic feature-hashing vector, pure-Python, needs no
  download. Runs in this sandbox (HF downloads are blocked). NOT semantic — it's a
  vector-space fallback so the dense-retrieval PATH is exercisable offline.

`get_embedder()` picks neural when available, else falls back. Honest: in this
sandbox you get the hashing fallback; at deploy you get true semantic embeddings.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

from app.config import settings


def _tok(text: str) -> list[str]:
    text = re.sub(r"[_\W]+", " ", text)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return [t for t in text.lower().split() if t]


class Embedder(Protocol):
    name: str
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    """Feature-hashing embedding (offline, deterministic). Vector-space, not semantic."""
    name = "hashing(offline-fallback)"

    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for tok in _tok(t):
                h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
                v[h % self.dim] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out


class FastEmbedEmbedder:
    """Real neural embeddings via fastembed/ONNX. Requires a model download (deploy)."""
    def __init__(self, model: str = "BAAI/bge-small-en-v1.5"):
        from fastembed import TextEmbedding
        self._m = TextEmbedding(model)
        self.name = f"fastembed:{model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self._m.embed(list(texts))]


def get_embedder() -> Embedder:
    mode = settings.embedder
    if mode in ("neural", "auto"):
        try:
            e = FastEmbedEmbedder()
            e.embed(["probe"])          # forces the download; fails offline
            return e
        except Exception:
            if mode == "neural":
                raise
    return HashingEmbedder()

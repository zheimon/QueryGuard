# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
PII masking — role-based + defense-in-depth.

Two layers so PII can't leak even if the SQL is "valid":
  1. Column-level: result columns that are known PII (from the catalog) are masked
     unless the caller's role is authorized to see them.
  2. Value-level (defense in depth): every string value is scrubbed for PII patterns
     (email, phone, PAN, Aadhaar, card) — catches PII that slips through via aliases,
     concatenations, or free-text columns.

Authorized roles (e.g. "admin") see raw data; everyone else gets masked output.
"""

from __future__ import annotations

import re

MASK = "***"

_PATTERNS = [
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),          # email
    re.compile(r"\+?\d[\d\-\s]{8,}\d"),                                      # phone
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),                                   # PAN
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),                                # Aadhaar
    re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b"),                  # card
]

ROLES_WITH_PII = {"admin"}


def scrub_text(s: str) -> str:
    for pat in _PATTERNS:
        s = pat.sub(MASK, s)
    return s


class PIIMasker:
    def __init__(self, pii_columns, roles_with_pii=ROLES_WITH_PII):
        self.pii_columns = {c.lower() for c in pii_columns}
        self.roles_with_pii = set(roles_with_pii)

    def mask_rows(self, columns: list[str], rows, role: str) -> list[dict]:
        """Return rows as dicts, PII masked unless `role` is authorized."""
        authorized = role in self.roles_with_pii
        out: list[dict] = []
        for row in rows:
            d = dict(row) if isinstance(row, dict) else dict(zip(columns, row))
            if not authorized:
                for k, v in d.items():
                    if k.lower() in self.pii_columns:
                        d[k] = MASK
                    elif isinstance(v, str):
                        d[k] = scrub_text(v)  # defense in depth
            out.append(d)
        return out


def pii_columns_from_catalog(catalog) -> set[str]:
    cols: set[str] = set()
    for t in catalog.tables:
        cols.update(t.pii_columns())
    return cols

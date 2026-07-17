# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Build a DuckDB copy of the SQLite demo data on demand (for engine switching in the UI)."""

from __future__ import annotations

import os
import sqlite3

import duckdb

_TYPE = {"INTEGER": "BIGINT", "REAL": "DOUBLE", "TEXT": "VARCHAR", "": "VARCHAR"}


def sqlite_to_duckdb(sqlite_path: str, duckdb_path: str, overwrite: bool = False) -> str:
    if os.path.exists(duckdb_path) and not overwrite:
        return duckdb_path
    if os.path.exists(duckdb_path):
        os.remove(duckdb_path)
    src = sqlite3.connect(sqlite_path)
    dst = duckdb.connect(duckdb_path)
    tables = [r[0] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for t in tables:
        info = src.execute(f"PRAGMA table_info({t})").fetchall()
        coldefs = ", ".join(f'"{c[1]}" {_TYPE.get(c[2].upper(), "VARCHAR")}' for c in info)
        dst.execute(f"CREATE TABLE {t} ({coldefs})")
        rows = src.execute(f"SELECT * FROM {t}").fetchall()
        if rows:
            ph = ",".join(["?"] * len(info))
            dst.executemany(f"INSERT INTO {t} VALUES ({ph})", rows)
    dst.close()
    src.close()
    return duckdb_path

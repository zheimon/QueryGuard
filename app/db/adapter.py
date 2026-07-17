# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Database adapter — one interface over ANY SQL database via SQLAlchemy.

Point it at a real company database with a URL:
    sqlite:///data/company.db
    postgresql+psycopg://user:pass@host/db
    duckdb:///warehouse.duckdb
    mysql+pymysql://user:pass@host/db

Provides, uniformly across engines:
  - introspect():        reflect tables + columns (no engine-specific SQL)
  - execute_readonly():  run a query with connection-level read-only enforcement
                         (defense-in-depth beneath the SQL guard) + never commits
  - sqlglot_dialect:     so the guard validates in the target SQL dialect

This is what lets the same governed agent serve SQLite in a demo and Postgres in
production with only a URL change.
"""

from __future__ import annotations

from sqlalchemy import create_engine, inspect, text

# SQLAlchemy dialect name -> sqlglot dialect name
_SQLGLOT = {
    "sqlite": "sqlite", "postgresql": "postgres", "mysql": "mysql",
    "duckdb": "duckdb", "mssql": "tsql", "mariadb": "mysql",
}


class DatabaseAdapter:
    def __init__(self, url: str, statement_timeout_ms: int = 5000):
        self.url = url
        self.engine = create_engine(url, pool_pre_ping=True)
        self.dialect = self.engine.dialect.name
        self.statement_timeout_ms = statement_timeout_ms

    @property
    def sqlglot_dialect(self) -> str:
        return _SQLGLOT.get(self.dialect, self.dialect)

    def introspect(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """Return [(table_name, [(column_name, type_str), ...]), ...] for every table."""
        insp = inspect(self.engine)
        out = []
        for name in insp.get_table_names():
            cols = [(c["name"], str(c["type"])) for c in insp.get_columns(name)]
            out.append((name, cols))
        return out

    def execute_readonly(self, sql: str) -> tuple[list[str], list[tuple]]:
        with self.engine.connect() as conn:
            self._enforce_readonly(conn)
            result = conn.execute(text(sql))
            cols = list(result.keys())
            rows = [tuple(r) for r in result.fetchall()]
            conn.rollback()  # belt-and-suspenders: never persist anything
            return cols, rows

    def _enforce_readonly(self, conn) -> None:
        """Connection-level read-only, per dialect (beneath the SQL guard)."""
        d = self.dialect
        if d == "sqlite":
            conn.exec_driver_sql("PRAGMA query_only = ON")
        elif d in ("postgresql",):
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET statement_timeout = {self.statement_timeout_ms}")
        elif d in ("mysql", "mariadb"):
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        # duckdb / others: the upstream SQL guard is the enforcement point.


def to_url(db_path_or_url: str) -> str:
    """Accept either a full SQLAlchemy URL or a bare sqlite file path."""
    return db_path_or_url if "://" in db_path_or_url else f"sqlite:///{db_path_or_url}"

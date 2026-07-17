# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Schema catalog — introspects the company database into a structured catalog
used for (a) schema retrieval to ground SQL generation, and (b) governance
(which columns are PII, which tables exist).

The catalog is the single source of truth about the schema. Nothing downstream
invents table or column names.
"""

from __future__ import annotations

from dataclasses import dataclass, field


# Curated, human-readable descriptions improve retrieval and prompt grounding.
TABLE_DESCRIPTIONS: dict[str, str] = {
    "customers": "Registered customers and their contact and account details, "
                 "including city, country, subscription segment and signup date.",
    "products": "Product catalog with category and unit price.",
    "orders": "Customer orders with date, status and total amount.",
    "order_items": "Line items within each order: product, quantity, unit price.",
    "support_tickets": "Customer support tickets with subject, status and priority.",
}

# Columns that expose personal data. The governance layer (Phase 4) enforces this;
# defined here because the catalog is the schema's source of truth.
PII_COLUMNS: dict[str, set[str]] = {
    "customers": {"email", "phone"},
}


@dataclass
class Column:
    name: str
    type: str
    is_pii: bool = False


@dataclass
class Table:
    name: str
    columns: list[Column]
    description: str = ""
    ddl: str = ""

    def column_names(self) -> list[str]:
        return [c.name for c in self.columns]

    def pii_columns(self) -> list[str]:
        return [c.name for c in self.columns if c.is_pii]

    def searchable_text(self) -> str:
        """Text used to index this table for retrieval."""
        cols = " ".join(c.name for c in self.columns)
        return f"{self.name} {cols} {self.description}"

    def render_ddl(self) -> str:
        return self.ddl.strip()


@dataclass
class Catalog:
    tables: list[Table] = field(default_factory=list)

    def get(self, name: str) -> Table | None:
        for t in self.tables:
            if t.name == name:
                return t
        return None

    def table_names(self) -> list[str]:
        return [t.name for t in self.tables]


def _render_ddl(name: str, columns: list[Column]) -> str:
    body = ",\n  ".join(f"{c.name} {c.type}" for c in columns)
    return f"CREATE TABLE {name} (\n  {body}\n)"


def build_catalog(adapter) -> Catalog:
    """Build a Catalog from any database via a DatabaseAdapter (engine-agnostic)."""
    tables: list[Table] = []
    for name, cols in adapter.introspect():
        pii = PII_COLUMNS.get(name, set())
        columns = [Column(name=c, type=typ, is_pii=(c in pii)) for c, typ in cols]
        tables.append(Table(
            name=name,
            columns=columns,
            description=TABLE_DESCRIPTIONS.get(name, ""),
            ddl=_render_ddl(name, columns),
        ))
    return Catalog(tables=tables)


def load_catalog(db_path_or_url: str) -> Catalog:
    """Convenience: build a catalog from a sqlite path or any SQLAlchemy URL."""
    from app.db.adapter import DatabaseAdapter, to_url
    return build_catalog(DatabaseAdapter(to_url(db_path_or_url)))

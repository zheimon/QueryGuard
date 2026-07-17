# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Prompt construction + grounded answer synthesis."""

from __future__ import annotations

import re

SYSTEM = (
    "You are a careful analytics assistant. Given a database schema and a question, "
    "return ONE read-only SELECT query that answers it. "
    "Output ONLY the raw SQL — no markdown code fences, no comments, no explanation."
)


_LANG_NAME = {"en": "English", "de": "German", "ja": "Japanese", "nl": "Dutch"}


def build_prompt(schema_ddl: str, question: str, dialect: str = "sql", language: str = "en") -> str:
    hint = ""
    if language != "en":
        hint = (f"The user may ask in {_LANG_NAME.get(language, language)}; understand it and "
                f"generate correct SQL over the English schema (keep table/column names as-is).\n")
    return (
        f"Target SQL dialect: {dialect}.\n{hint}"
        f"Schema (only these tables/columns exist):\n{schema_ddl}\n\n"
        f"Question: {question}\n\n"
        "Return a single SELECT query. Do not modify data. Output raw SQL only."
    )


# Localized answer scaffolding (data values stay language-neutral).
_SUMM = {
    "en": {"none": "No matching data was found, so I can't answer that from the database.",
           "rows": "{n} row(s){more}. Columns: {cols}. Top rows: {preview}",
           "more": " (showing 5 of {n})"},
    "de": {"none": "Es wurden keine passenden Daten gefunden – das kann ich aus der Datenbank nicht beantworten.",
           "rows": "{n} Zeile(n){more}. Spalten: {cols}. Erste Zeilen: {preview}",
           "more": " (5 von {n} angezeigt)"},
    "ja": {"none": "該当するデータが見つからなかったため、データベースからは回答できません。",
           "rows": "{n} 行{more}。列: {cols}。先頭の行: {preview}",
           "more": "（{n} 件中 5 件を表示）"},
    "nl": {"none": "Er zijn geen overeenkomende gegevens gevonden, dus dit kan ik niet uit de database beantwoorden.",
           "rows": "{n} rij(en){more}. Kolommen: {cols}. Bovenste rijen: {preview}",
           "more": " (5 van {n} weergegeven)"},
}


def clean_sql(text: str) -> str:
    """Normalize real-LLM output into bare SQL: strip ```sql fences and 'SQL:' labels."""
    t = (text or "").strip()
    m = re.search(r"```(?:sql)?\s*(.*?)```", t, re.DOTALL | re.IGNORECASE)
    if m:
        t = m.group(1).strip()
    t = re.sub(r"^\s*sql\s*:\s*", "", t, flags=re.IGNORECASE)
    return t.strip()


def summarize(question: str, columns: list[str], rows: list[dict], language: str = "en") -> str:
    """
    Build the answer ONLY from returned rows (grounding), localized to `language`.
    Never invents facts: if there are no rows, it says so instead of guessing.
    """
    t = _SUMM.get(language, _SUMM["en"])
    if not rows:
        return t["none"]
    if len(rows) == 1 and len(columns) == 1:
        (only_val,) = rows[0].values()
        return f"{columns[0]}: {only_val}"          # scalar answer is language-neutral
    more = "" if len(rows) <= 5 else t["more"].format(n=len(rows))
    return t["rows"].format(n=len(rows), more=more, cols=", ".join(columns), preview=rows[:5])

# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Multi-language: answers are localized (English / German / Japanese)."""

from conftest import auth_client

from app.agent.prompt import summarize

client = auth_client()   # signed in as the admin test account
COLS = ["city", "revenue"]
ROWS = [{"city": "Delhi", "revenue": 100}, {"city": "Pune", "revenue": 50}]


def test_summarize_localized():
    assert "row(s)" in summarize("q", COLS, ROWS, "en")
    assert "Zeile" in summarize("q", COLS, ROWS, "de")
    assert "行" in summarize("q", COLS, ROWS, "ja")
    assert "rij" in summarize("q", COLS, ROWS, "nl")


def test_no_data_localized():
    assert "keine passenden" in summarize("q", COLS, [], "de")
    assert "回答できません" in summarize("q", COLS, [], "ja")
    assert "geen overeenkomende" in summarize("q", COLS, [], "nl")


def test_query_endpoint_language():
    de = client.post("/query", json={"question": "total revenue by city",
                                     "role": "analyst", "language": "de"}).json()
    assert "Zeile" in de["answer"]
    ja = client.post("/query", json={"question": "total revenue by city",
                                     "role": "analyst", "language": "ja"}).json()
    assert "行" in ja["answer"]
    nl = client.post("/query", json={"question": "total revenue by city",
                                     "role": "analyst", "language": "nl"}).json()
    assert "rij" in nl["answer"]

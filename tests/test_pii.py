# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""Tests for PII masking (role-based + defense-in-depth)."""

import pytest

from app.governance.pii import PIIMasker, scrub_text

PII_COLS = {"email", "phone"}


@pytest.fixture
def masker():
    return PIIMasker(PII_COLS)


def test_analyst_gets_pii_columns_masked(masker):
    cols = ["name", "email", "phone", "city"]
    rows = [("Aarav Sharma", "aarav@example.com", "+91-9812345678", "Delhi")]
    out = masker.mask_rows(cols, rows, role="analyst")[0]
    assert out["email"] == "***"
    assert out["phone"] == "***"
    assert out["name"] == "Aarav Sharma"   # non-PII preserved
    assert out["city"] == "Delhi"


def test_admin_sees_raw(masker):
    cols = ["email"]
    rows = [("aarav@example.com",)]
    out = masker.mask_rows(cols, rows, role="admin")[0]
    assert out["email"] == "aarav@example.com"


def test_defense_in_depth_scrubs_email_in_freetext(masker):
    # PII hidden inside a non-PII column must still be scrubbed for non-admins
    cols = ["subject"]
    rows = [("please email me at leak@example.com about refund",)]
    out = masker.mask_rows(cols, rows, role="support")[0]
    assert "leak@example.com" not in out["subject"]
    assert "***" in out["subject"]


def test_scrub_patterns():
    assert "***" in scrub_text("call +91-9812345678")
    assert "***" in scrub_text("PAN ABCDE1234F")
    assert scrub_text("just plain text") == "just plain text"

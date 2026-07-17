# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""LLM provider interface. Everything downstream depends on this, not on a vendor."""

from __future__ import annotations

from typing import Protocol


class LLM(Protocol):
    def generate(self, prompt: str, system: str | None = None) -> str:
        """Return the model's text completion for `prompt`."""
        ...

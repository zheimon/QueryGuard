# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Audit log — every question, the SQL run (or why it was blocked), role, and row
count. Real data agents need an immutable trail for compliance; this is the
append-only version.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field


@dataclass
class AuditLog:
    path: str | None = None            # if set, also append to a JSONL file
    entries: list[dict] = field(default_factory=list)

    def log(self, *, question: str, role: str, sql: str, allowed: bool,
            reason: str, row_count: int) -> None:
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "role": role,
            "question": question,
            "sql": sql,
            "allowed": allowed,
            "reason": reason,
            "row_count": row_count,
        }
        self.entries.append(entry)
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps(entry) + "\n")

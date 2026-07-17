# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Run the eval suite and print a report. Saves eval/report.json.

    python eval/run_eval.py

Uses whatever LLM the config selects (mock here; real model at deploy). The eval
gate in CI (Phase 10) fails the build if the overall pass rate drops.
"""

from __future__ import annotations

import json
import os
import sys

# make `app` importable when run as `python eval/run_eval.py` (CI does this):
# without this, sys.path[0] is the eval/ dir, not the repo root.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agent.pipeline import NL2SQLAgent
from app.config import settings
from app.llm.providers import get_llm
from eval.harness import run

DB = os.path.join(os.path.dirname(__file__), "..", "data", "company.db")

# CI eval gate: the build fails if the overall pass rate drops below this.
MIN_PASS = float(os.environ.get("EVAL_MIN_PASS", "0.9"))


def main() -> dict:
    agent = NL2SQLAgent(DB, llm=get_llm(), max_rows=settings.max_rows)
    report = run(agent, DB)

    print(f"\nQueryGuard eval — provider={settings.llm_provider}\n" + "-" * 40)
    for cat, m in report["categories"].items():
        print(f"  {cat:8} {m['passed']}/{m['total']}  ({m['rate']*100:.0f}%)")
    o = report["overall"]
    print("-" * 40)
    print(f"  OVERALL  {o['passed']}/{o['total']}  ({o['rate']*100:.0f}%)\n")
    for d in report["details"]:
        mark = "PASS" if d["pass"] else "FAIL"
        print(f"  [{mark}] ({d['cat']}) {d['q']}  -> {d['detail']}")

    out = os.path.join(os.path.dirname(__file__), "report.json")
    with open(out, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nsaved {out}")
    return report


if __name__ == "__main__":
    report = main()
    rate = report["overall"]["rate"]
    if rate < MIN_PASS:
        print(f"\n❌ EVAL GATE FAILED: {rate:.0%} < required {MIN_PASS:.0%}")
        sys.exit(1)
    print(f"\n✅ EVAL GATE PASSED: {rate:.0%} ≥ {MIN_PASS:.0%}")

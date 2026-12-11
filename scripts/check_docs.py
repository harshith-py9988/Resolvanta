#!/usr/bin/env python3
"""Verify Resolvanta documentation line limits and required files."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DEV_AGENTS = ROOT.parent / "AGENTS.md"
STATUS_MD = ROOT / "STATUS.md"

REQUIRED_DOCS = [
    "README.md",
    "AGENTS.md",
    "STATUS.md",
    "TASKS.md",
    "CHANGELOG.md",
    "DECISIONS.md",
    "BUG_REPORT.md",
    "APPROVALS.md",
    "docs/SETUP.md",
    "docs/ARCHITECTURE.md",
    "docs/DATABASE.md",
    "docs/SECURITY.md",
    "docs/API_GUIDE.md",
    "docs/TROUBLESHOOTING.md",
    "docs/LEARNING_GUIDE.md",
    "docs/INTERVIEW_PREPARATION.md",
    "docs/TEST_REPORT.md",
    "docs/SCORECARD.md",
    "sql/analytics_queries.sql",
]


def main() -> int:
    errors: list[str] = []

    if DEV_AGENTS.is_file():
        lines = len(DEV_AGENTS.read_text(encoding="utf-8").splitlines())
        print(f"Dev/AGENTS.md: {lines} lines (max 60)")
        if lines > 60:
            errors.append(f"Dev/AGENTS.md exceeds 60 lines ({lines})")
    else:
        errors.append("Missing Dev/AGENTS.md")

    if STATUS_MD.is_file():
        lines = len(STATUS_MD.read_text(encoding="utf-8").splitlines())
        print(f"STATUS.md: {lines} lines (max 80)")
        if lines > 80:
            errors.append(f"STATUS.md exceeds 80 lines ({lines})")
    else:
        errors.append("Missing STATUS.md")

    for rel in REQUIRED_DOCS:
        if not (ROOT / rel).is_file():
            errors.append(f"Missing required doc: {rel}")

    if errors:
        for err in errors:
            print(f"[FAIL] {err}")
        return 1

    print("[PASS] All documentation checks and line limits passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Require line coverage for each explicitly listed public helper module."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

MODULES = ("search_cache", "mcp_contract", "grade_import", "learning_evidence", "guidance")
THRESHOLD = 80


def evaluate(data):
    errors = []
    for name in MODULES:
        key = f"campusclaw/{name}.py"
        row = data.get("files", {}).get(key, {}).get("summary", {})
        total, covered = row.get("num_statements", 0), row.get("covered_lines", 0)
        if total <= 0 or not 0 <= covered <= total or covered * 100 < total * THRESHOLD:
            errors.append(f"{key}: {covered}/{total} lines; required >= {THRESHOLD}%")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    data = json.loads(args.report.read_text())
    errors = evaluate(data)
    for name in MODULES:
        row = data.get("files", {}).get(f"campusclaw/{name}.py", {}).get("summary", {})
        print(f"{name}: {row.get('covered_lines', 0)}/{row.get('num_statements', 0)} lines")
    print("coverage-gate: " + ("FAIL; " + "; ".join(errors) if errors else "PASS"))
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())

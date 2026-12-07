"""Mutate a test fixture only in a temporary directory and restore it."""

from __future__ import annotations

import difflib
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from scripts.delivery_common import ROOT, source_snapshot


def main():
    output = ROOT / "reports/quality/gate"
    output.mkdir(parents=True, exist_ok=True)
    original = (ROOT / "tests/test_quality_gates.py").read_text()
    wrong = original.replace('"p95_ms": 500,', '"p95_ms": 501,', 1)
    assert wrong != original
    (output / "mutation.diff").write_text(
        "".join(
            difflib.unified_diff(
                original.splitlines(True),
                wrong.splitlines(True),
                fromfile="tests/test_quality_gates.py",
                tofile="tests/test_quality_gates.py",
            )
        )
    )
    runs = []
    with tempfile.TemporaryDirectory(prefix="campusclaw-quality-gate-") as folder:
        target = Path(folder) / "test_quality_gate.py"
        for phase, source in (("red", wrong), ("green", original)):
            target.write_text(source)
            run = subprocess.run(
                [sys.executable, "-m", "pytest", str(target), "-q"],
                cwd=ROOT,
                env={**os.environ, "PYTHONPATH": str(ROOT)},
                capture_output=True,
                text=True,
                timeout=60,
            )
            (output / (phase + ".txt")).write_text(run.stdout + run.stderr)
            runs.append(
                {
                    "phase": phase,
                    "command": "python -m pytest <isolated-test> -q",
                    "exit_code": run.returncode,
                    "time": datetime.now(UTC).isoformat(),
                }
            )
    assert runs[0]["exit_code"] == 1 and runs[1]["exit_code"] == 0
    (output / "result.json").write_text(
        json.dumps(
            {
                "runs": runs,
                "source": source_snapshot(),
                "project_commits_created": False,
                "main_worktree_untouched": True,
            },
            indent=2,
        )
    )
    print("quality red/green: test fixture p95 500->501 rejected; restored test passed")


if __name__ == "__main__":
    main()

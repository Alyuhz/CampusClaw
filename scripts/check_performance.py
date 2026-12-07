"""Fixed CI profile: validate complete real HTTP measurements, never empty success."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

P95_MS = 500
MIN_RPS = 10
MIN_SAMPLES = 20


def evaluate(data):
    errors = []
    expected = {
        (v, e, c, 0)
        for v in ("before", "after")
        for e in ("submit", "query", "search")
        for c in (1, 4)
    }
    seen = set()
    parameters = data.get("parameters", {})
    if (
        parameters.get("duration") != 2
        or parameters.get("warmup") != 1
        or parameters.get("repeats") != 1
        or parameters.get("concurrency") != [1, 4]
        or parameters.get("workers") != 2
        or parameters.get("threads_per_worker") != 4
    ):
        errors.append("unexpected workload parameters")
    for row in data.get("cases", []):
        key = (row.get("variant"), row.get("endpoint"), row.get("concurrency"), row.get("repeat"))
        if key not in expected or key in seen:
            errors.append(f"unexpected/duplicate case: {key}")
        seen.add(key)
        values = [row.get(k) for k in ("p95_ms", "throughput", "error_rate", "samples")]
        if any(type(v) not in (float, int) or not math.isfinite(v) for v in values):
            errors.append(f"invalid metrics: {key}")
            continue
        p95, rps, error, samples = values
        if p95 < 0 or p95 > P95_MS or rps < MIN_RPS or error != 0 or samples < MIN_SAMPLES:
            errors.append(f"threshold exceeded: {key}; p95={p95}, rps={rps}, errors={error}")
    if seen != expected:
        errors.append("incomplete workload matrix")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    errors = evaluate(json.loads(args.report.read_text()))
    for error in errors:
        print(error)
    print("performance-gate: " + ("FAIL" if errors else "PASS"))
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())

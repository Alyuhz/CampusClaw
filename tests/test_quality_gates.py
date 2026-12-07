import copy
import math

import pytest

from scripts.check_coverage import MODULES
from scripts.check_coverage import evaluate as coverage_errors
from scripts.check_performance import evaluate as performance_errors


def coverage_fixture():
    return {
        "files": {
            f"campusclaw/{name}.py": {"summary": {"num_statements": 100, "covered_lines": 80}}
            for name in MODULES
        }
    }


def performance_fixture():
    return {
        "parameters": {
            "duration": 2,
            "warmup": 1,
            "repeats": 1,
            "concurrency": [1, 4],
            "workers": 2,
            "threads_per_worker": 4,
        },
        "cases": [
            {
                "variant": v,
                "endpoint": e,
                "concurrency": c,
                "repeat": 0,
                "p95_ms": 500,
                "throughput": 10,
                "error_rate": 0,
                "samples": 20,
            }
            for v in ("before", "after")
            for e in ("submit", "query", "search")
            for c in (1, 4)
        ],
    }


def test_coverage_threshold_is_per_module_and_missing_is_failure():
    data = coverage_fixture()
    assert not coverage_errors(data)
    data["files"]["campusclaw/grade_import.py"]["summary"]["covered_lines"] = 79
    assert coverage_errors(data)
    del data["files"]["campusclaw/grade_import.py"]
    assert coverage_errors(data)
    assert coverage_errors({})


@pytest.mark.parametrize(
    "field,value",
    [
        ("p95_ms", 501),
        ("p95_ms", math.nan),
        ("throughput", 9.99),
        ("error_rate", 0.001),
        ("samples", 19),
        ("p95_ms", None),
    ],
)
def test_performance_rejects_bad_measurements(field, value):
    data = performance_fixture()
    assert not performance_errors(data)
    data["cases"][0][field] = value
    assert performance_errors(data)


def test_performance_rejects_missing_duplicate_and_wrong_workload():
    data = performance_fixture()
    data["cases"].pop()
    assert performance_errors(data)
    data = performance_fixture()
    data["cases"].append(copy.deepcopy(data["cases"][0]))
    assert performance_errors(data)
    data = performance_fixture()
    data["parameters"]["workers"] = 1
    assert performance_errors(data)
    assert performance_errors({})

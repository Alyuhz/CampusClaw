"""Run URL-organized API cases and render an ignored local HTML report."""

import argparse
import html
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "apitest/cases"
REPORT = ROOT / "apitest/reports/index.html"


def case_files():
    return sorted(
        path
        for path in CASES.rglob("*.py")
        if path.stem in {"GET", "POST", "PUT", "PATCH", "DELETE"} or path.name.startswith("test_")
    )


def endpoint(classname):
    bits = classname.split(".")
    if bits[-1] in {"GET", "POST", "PUT", "PATCH", "DELETE"} and "cases" in bits:
        index = bits.index("cases")
        return f"{bits[-1]} /{'/'.join(bits[index + 1 : -1])}"
    return classname


def render(xml, target, returncode):
    rows = []
    outcomes = {}
    if xml.exists():
        for case in ET.parse(xml).iter("testcase"):
            status = "通过"
            for kind, label in (
                ("failure", "断言失败"),
                ("error", "执行错误"),
                ("skipped", "跳过"),
            ):
                if case.find(kind) is not None:
                    # Assertion details can include cookies or arbitrary response bodies.
                    status = label
                    break
            classname, name = case.get("classname", ""), case.get("name", "")
            outcomes[classname.replace(".", "/") + ".py::" + name] = {
                "通过": "passed",
                "断言失败": "failure",
                "执行错误": "error",
                "跳过": "skipped",
            }[status]
            cells = [
                endpoint(case.get("classname", "")),
                case.get("name", ""),
                status,
                case.get("time", ""),
            ]
            rows.append("<tr>" + "".join(f"<td>{html.escape(x)}</td>" for x in cells) + "</tr>")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CampusClaw 接口测试</title>'
        "<h1>CampusClaw 接口测试</h1>"
        f"<p>退出码 {returncode}，已记录 {len(rows)} 个用例</p>"
        "<table><thead><tr><th>接口</th><th>场景</th><th>结果</th><th>耗时（秒）</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table></html>",
        encoding="utf-8",
    )
    target.with_suffix(".json").write_text(json.dumps(outcomes, indent=2) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--output", type=Path, default=REPORT)
    parser.add_argument("-k", dest="match")
    args = parser.parse_args(argv)
    files = args.cases or case_files()
    selectors = ["-k", args.match] if args.match else []
    environment = {
        key: value
        for key, value in os.environ.items()
        if key
        not in {
            "GLM_API_KEY",
            "DATABASE_PATH",
            "FLASK_SECRET_KEY",
            "JWT_SECRET_KEY",
            "CAMPUSCLAW_EVIDENCE_DIR",
            "TELEMETRY_ENABLED",
            "METRICS_TOKEN",
        }
    }
    with tempfile.TemporaryDirectory(prefix="campusclaw-api-") as folder:
        xml = Path(folder) / "results.xml"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "--import-mode=importlib",
                "--tb=line",
                f"--junitxml={xml}",
                *selectors,
                *map(str, files),
            ],
            cwd=ROOT,
            env=environment,
            check=False,
        )
        render(xml, args.output, result.returncode)
    print(f"接口报告 {args.output}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

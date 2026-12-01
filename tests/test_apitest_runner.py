import subprocess
import sys

from scripts.delivery_common import ROOT


def test_runner_red_green_and_ignored_html(tmp_path):
    # Intentionally fail only a fixture script in a disposable directory.
    case = tmp_path / "POST.py"
    output = tmp_path / "report.html"
    for expected, code in [(2, 1), (1, 0)]:
        case.write_text(
            "import sqlite3\n"
            "def test_database_result():\n"
            "    db = sqlite3.connect(':memory:')\n"
            "    db.execute('CREATE TABLE messages (content TEXT)')\n"
            "    db.execute(\"INSERT INTO messages VALUES ('sample')\")\n"
            f"    assert db.execute('SELECT count(*) FROM messages').fetchone()[0] == {expected}\n"
            "    db.close()\n"
        )
        result = subprocess.run(
            [sys.executable, "apitest/run_all.py", str(case), "--output", str(output)],
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
        assert result.returncode == code, result.stdout.decode()
        assert f"退出码 {code}" in output.read_text()
        assert "test_database_result" in output.read_text()
        assert ("断言失败" if code else "通过") in output.read_text()
    assert (
        subprocess.run(
            ["git", "check-ignore", "apitest/reports/index.html"],
            cwd=ROOT,
            check=False,
        ).returncode
        == 0
    )
    tracked = subprocess.check_output(
        ["git", "ls-files", "--", "apitest/reports"],
        cwd=ROOT,
        text=True,
    )
    assert not tracked

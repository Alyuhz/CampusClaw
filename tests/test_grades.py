import json
import shutil
from pathlib import Path
from threading import Thread

from werkzeug.serving import make_server

from apitest.cases.test_grades import HEADER, VALID
from campusclaw import create_app, db
from tests.test_guided_assistant_http import login_page, swagger_try


def test_grade_migration_preserves_existing_accounts(app, tmp_path, monkeypatch):
    current = db.MIGRATIONS_DIR
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    for migration in current.glob("*.sql"):
        if not migration.name.startswith("007_"):
            shutil.copy(migration, baseline)
    config = {**app.config, "DATABASE_PATH": tmp_path / "upgrade.sqlite3"}
    monkeypatch.setattr(db, "MIGRATIONS_DIR", baseline)
    with create_app(config).app_context():
        before = dict(db.get_user_by_username("student-a"))
    monkeypatch.setattr(db, "MIGRATIONS_DIR", current)
    with create_app(config).app_context():
        assert dict(db.get_user_by_username("student-a")) == before
        assert db.grade_students("class-a")[0]["student_number"] is None


def test_grade_import_and_interactive_chart_in_browser(app):
    from playwright.sync_api import expect, sync_playwright

    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_port}"
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    try:
        with sync_playwright() as playwright:
            options = {"executable_path": str(chrome)} if chrome.exists() else {}
            browser = playwright.chromium.launch(**options)
            teacher = browser.new_page()
            teacher.goto(root + "/?page=grades")
            login_page(teacher, "teacher-a", "teacher-pass")
            teacher.get_by_text("导入成绩", exact=True).first.click()
            bindings = teacher.locator("#grades-bind")
            bindings.locator("select").select_option(label="student-a")
            bindings.locator("[name=student_number]").fill("00123")
            bindings.locator("[name=name]").fill("测试同学")
            bindings.get_by_role("button", name="保存绑定").click()
            expect(teacher.locator("#grades-import-status")).to_have_text("已绑定学生")
            form = teacher.locator("#grades-import")
            form.locator("[name=title]").fill("期中")
            form.locator("[name=year]").fill("2026")
            form.locator("[name=semester]").select_option("2")
            form.locator("[name=file]").set_input_files(
                {
                    "name": "grade.csv",
                    "mimeType": "text/csv",
                    "buffer": (HEADER + VALID).encode(),
                }
            )
            form.get_by_role("button", name="导入成绩").click()
            expect(teacher.locator("#grades-import-status")).to_have_text("已导入 2 条成绩")
            expect(teacher.locator("#grades-table")).to_contain_text("120/150")
            student = browser.new_page(has_touch=True, reduced_motion="reduce")
            student.goto(root + "/?page=grades")
            login_page(student, "student-a", "student-pass")
            expect(student.locator("#grades-teacher")).to_be_hidden()
            expect(student.locator("#grades-chart-caption")).to_contain_text("全科得分率")
            points = student.locator(".grade-point")
            expect(points).to_have_count(2)
            points.first.hover()
            expect(student.locator("#grades-tooltip")).to_contain_text("80%")
            student.locator("#grades-subject").select_option("数学")
            expect(student.locator("#grades-chart-caption")).to_contain_text("单科原始分")
            expect(points).to_have_count(1)
            points.first.focus()
            expect(student.locator("#grades-tooltip")).to_contain_text("120/150")
            points.first.tap()
            expect(student.locator("#grades-tooltip")).to_contain_text("期中")
            student.locator("#grades-view").select_option("history")
            expect(student.locator("#grades-table")).to_contain_text("120/150")
            swagger = browser.new_page()
            swagger.goto(root + "/swagger/")
            login = swagger_try(
                swagger,
                "post",
                "/api/v1/auth/login",
                {
                    "username": "teacher-a",
                    "password": "teacher-pass",
                },
            )
            token = login.json()["data"]["token"]
            swagger.evaluate("(token) => ui.preauthorizeApiKey('bearerAuth', token)", token)
            operation = swagger.locator(".opblock-get").filter(
                has=swagger.locator('[data-path="/api/v1/grades/analysis"]')
            )
            operation.locator(".opblock-summary-control").click()
            operation.get_by_role("button", name="Try it out").click()
            operation.locator('tr[data-param-name="year"] input').fill("2026")
            operation.locator('tr[data-param-name="semester"] select').select_option("2")
            with swagger.expect_response(
                lambda response: "/api/v1/grades/analysis?" in response.url
            ) as received:
                operation.get_by_role("button", name="Execute").click()
            result = received.value
            assert result.status == 200
            assert {row["percent"] for row in result.json()["data"]["items"]} == {80.0}
            spec = json.loads(swagger.request.get(root + "/openapi.json").text())
            assert (
                "multipart/form-data"
                in spec["paths"]["/api/v1/grades/exams"]["post"]["requestBody"]["content"]
            )
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Thread

from werkzeug.serving import make_server

from apitest.cases.test_learning import NOTE, advice_body, model, post, prepare, read
from apitest.guided_assistant_support import identity
from campusclaw import create_app, db
from tests.test_guided_assistant_http import login_page
from tests.ui_support import choose_option


def test_learning_migration_and_generation_concurrency(app, tmp_path, monkeypatch):
    migrations = tmp_path / "old"
    migrations.mkdir()
    current = db.MIGRATIONS_DIR
    for migration in current.glob("*.sql"):
        if not migration.name.startswith("009_"):
            shutil.copyfile(migration, migrations / migration.name)
    config = {**app.config, "DATABASE_PATH": tmp_path / "upgrade.sqlite3"}
    monkeypatch.setattr(db, "MIGRATIONS_DIR", migrations)
    old = create_app(config)
    with old.app_context():
        before = dict(db.get_user_by_username("student-a"))
    monkeypatch.setattr(db, "MIGRATIONS_DIR", current)
    upgraded = create_app(config)
    with upgraded.app_context():
        assert dict(db.get_user_by_username("student-a")) == before
        assert db.get_db().execute("SELECT count(*) FROM error_notes").fetchone()[0] == 0

    prepare(app)
    first_entered, release = Event(), Event()
    calls = []

    def provider(kind, snapshot):
        calls.append(kind)
        first_entered.set()
        assert release.wait(5)
        return model(kind, snapshot)

    app.config["LEARNING_MODEL"] = provider
    body = advice_body()

    def generate():
        client, headers = identity(app, "student-a")
        return post(client, headers, "/advice", body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(generate)
        assert first_entered.wait(3)
        duplicate = generate()
        assert duplicate.status_code == 200
        assert duplicate.get_json()["data"]["status"] == "generating"
        release.set()
        completed = pending.result(timeout=5)
    assert completed.status_code == 201 and calls == ["advice"]


def test_expired_generation_and_model_failure_are_visible(app):
    student, headers = prepare(app)
    app.config["LEARNING_MODEL"] = lambda *_args: (_ for _ in ()).throw(TimeoutError())
    assert post(student, headers, "/advice", advice_body()).status_code == 503
    items = read(student, headers, "/advice").get_json()["data"]["items"]
    assert items[0]["status"] == "failed"


def test_learning_student_browser_flow(app):
    from playwright.sync_api import expect, sync_playwright

    prepare(app)
    app.config["LEARNING_MODEL"] = model
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_port}"
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                **({"executable_path": str(chrome)} if chrome.exists() else {})
            )
            page = browser.new_page()
            page.goto(root + "/?page=grades")
            login_page(page, "student-a", "student-pass")
            expect(page.locator("#advice-generate")).to_be_enabled()
            page.locator("#advice-generate").click()
            expect(page.locator("#advice-status")).to_have_text("AI 学习计划已生成")
            expect(page.locator(".learning-day")).to_have_count(7)
            expect(page.locator("#advice-content")).to_contain_text("125/150")
            page.locator("#advice-chat").click()
            expect(page.locator("#conversation-question")).to_be_enabled()
            expect(page.locator('[data-page="assistant"]')).to_be_visible()
            page.get_by_role("link", name="错题本", exact=True).click()
            form = page.locator("#note-form")
            choose_option(form.locator("[name=subject]"), "数学")
            form.locator("[name=question]").fill(NOTE["question"])
            form.locator("[name=own_answer]").fill(NOTE["own_answer"])
            form.locator("[name=cause]").fill(NOTE["cause"])
            form.locator("[name=tags]").fill("等式性质")
            form.get_by_role("button", name="保存错题").click()
            expect(page.locator("#note-status")).to_have_text("已保存")
            page.locator("#practice-generate").click()
            expect(page.locator("#practice-question")).to_contain_text("棋子")
            expect(page.locator("#practice-explanation")).to_be_hidden()
            answer = page.locator("#practice-answer")
            answer.locator("textarea").fill("x+6=16")
            answer.get_by_role("button", name="检查解答").click()
            expect(page.locator("#practice-feedback")).to_contain_text("请检查等式两边")
            page.locator("#practice-solution").click()
            expect(page.locator("#practice-explanation")).to_contain_text("x=10")
            choose_option(form.locator("[name=status]"), "mastered")
            form.get_by_role("button", name="保存错题").click()
            expect(page.locator("#notes-list")).to_contain_text("已掌握")
            page.on("dialog", lambda dialog: dialog.accept())
            page.locator("#note-delete").click()
            expect(page.locator("#notes-status")).to_contain_text("还没有符合条件")
            expect(page.locator("#notes-list")).to_be_empty()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

import os
from pathlib import Path
from threading import Thread

import pytest
from werkzeug.serving import make_server

from apitest.cases.test_learning import model, prepare
from tests.test_guided_assistant_http import login_page
from tests.ui_support import choose_option, navigate


@pytest.fixture()
def workspace_browser(app):
    from playwright.sync_api import sync_playwright

    prepare(app)
    app.config["LEARNING_MODEL"] = model
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
            browser = playwright.chromium.launch(
                **({"executable_path": str(chrome)} if chrome.exists() else {})
            )
            try:
                yield browser, f"http://127.0.0.1:{server.server_port}"
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("role", ["student", "teacher"])
def test_red_workspace_navigation_and_layout(workspace_browser, tmp_path, width, role):
    from playwright.sync_api import expect

    browser, root = workspace_browser
    page = browser.new_page(viewport={"width": width, "height": 900 if width == 1440 else 844})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(root + "/?page=grades")
    login_page(page, role + "-a", role + "-pass")
    expect(
        page.locator("#grades-term").locator("xpath=..").locator(".select-trigger")
    ).to_be_enabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    navigate(page, "解题助手")
    expect(page.locator('[data-page="assistant"]')).to_be_visible()
    page.go_back()
    expect(page.locator('[data-page="grades"]')).to_be_visible()
    if width == 390:
        page.locator("#nav-toggle").click()
        expect(page.locator("#nav-toggle")).to_have_attribute("aria-expanded", "true")
        page.keyboard.press("Escape")
        expect(page.locator("#nav-toggle")).to_be_focused()
        expect(page.locator("#nav-backdrop")).to_be_hidden()
    if role == "student":
        expect(page.locator("#learning-advice")).to_be_visible()
        assert page.locator("#learning-advice").evaluate(
            "node => node.compareDocumentPosition(document.getElementById('grades-table')) & 4"
        )
        navigate(page, "错题本")
        expect(page.locator("#note-form")).to_be_visible()
        choose_option(page.locator("#note-form [name=subject]"), "英语")
        expect(page.locator("#note-form [name=subject]")).to_have_value("英语")
    else:
        if width == 390:
            page.locator("#nav-toggle").click()
        expect(page.locator("#notebook-nav")).to_be_hidden()
        if width == 390:
            page.keyboard.press("Escape")
        navigate(page, "解题助手")
        page.locator("#guidance-settings summary").click()
        expect(page.locator("#class-prompt")).to_be_enabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    output = Path(os.environ.get("CAMPUS_UI_SCREENSHOTS", str(tmp_path)))
    output.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(output / f"{role}-{width}.png"), full_page=True, animations="disabled")
    assert not errors
    page.emulate_media(reduced_motion="reduce")
    assert (
        page.locator(".workspace-sidebar").evaluate(
            "node => getComputedStyle(node).transitionDuration"
        )
        == "0s"
    )
    if width == 390:
        page.locator("#nav-toggle").click()
    page.locator("#logout").click()
    expect(page.locator("#auth-card")).to_be_visible()
    page.close()


def test_custom_select_keyboard_dynamic_validation(workspace_browser, tmp_path):
    from playwright.sync_api import expect

    browser, root = workspace_browser
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(root + "/?page=notebook")
    login_page(page, "student-a", "student-pass")
    page.evaluate("""() => {
      const form = document.createElement('form'); form.id = 'probe-form';
      const label = document.createElement('label'); label.textContent = '测试选择';
      const select = document.createElement('select'); select.id = 'probe'; select.required = true;
      const choices = [['','请选择',false],['a','Alpha',false],
                       ['x','禁用项',true],['b','Beta',false]];
      for (const [value, title, disabled] of choices) {
        const option = new Option(title,value); option.disabled = disabled; select.append(option);
      }
      label.append(select); form.append(label);
      const submit = document.createElement('button');
      submit.textContent = '验证提交'; form.append(submit);
      window.probeChanges = 0; window.probeSubmits = 0;
      select.addEventListener('change',() => window.probeChanges++);
      form.addEventListener('submit',event => {event.preventDefault(); window.probeSubmits++;});
      document.getElementById('note-form').before(form);
    }""")
    select = page.locator("#probe")
    trigger = select.locator("xpath=..").locator(".select-trigger")
    expect(trigger).to_be_visible()
    page.get_by_role("button", name="验证提交").click()
    expect(trigger).to_be_focused()
    expect(trigger).to_have_attribute("aria-invalid", "true")
    assert page.evaluate("probeSubmits") == 0
    trigger.press("ArrowDown")
    trigger.press("End")
    trigger.press("Enter")
    expect(select).to_have_value("b")
    assert page.evaluate("probeChanges") == 1
    trigger.press("Enter")
    trigger.press("Home")
    trigger.press("Escape")
    expect(select).to_have_value("b")
    expect(trigger).to_be_focused()
    trigger.press("Enter")
    trigger.press("Home")
    trigger.press("ArrowDown")
    trigger.press("ArrowDown")
    trigger.press("Enter")
    expect(select).to_have_value("b")
    trigger.press("Enter")
    trigger.press("a")
    trigger.press("Enter")
    expect(select).to_have_value("a")
    assert page.evaluate("probeChanges") == 2
    trigger.press("Enter")
    menu = page.locator("#" + trigger.get_attribute("aria-controls"))
    box = menu.bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= 390
    trigger.press("Tab")
    expect(menu).to_be_hidden()
    page.evaluate("document.getElementById('probe').replaceChildren(new Option('新科目','new'))")
    expect(trigger).to_contain_text("新科目")
    trigger.click()
    expect(menu.get_by_role("option")).to_have_count(1)
    page.keyboard.press("Escape")
    page.evaluate("""() => {
      const select = document.getElementById('probe');
      select.replaceChildren(...Array.from({length:100}, (_,i) =>
        new Option('较长的科目与说明 '.repeat(4) + i, String(i))));
    }""")
    trigger.click()
    expect(menu.get_by_role("option")).to_have_count(100)
    assert menu.evaluate("node => node.scrollHeight > node.clientHeight")
    assert menu.bounding_box()["height"] <= 282
    trigger.press("End")
    trigger.press("Enter")
    expect(select).to_have_value("99")
    page.evaluate("document.getElementById('probe').disabled = true")
    expect(trigger).to_be_disabled()
    page.evaluate(
        "document.getElementById('probe').disabled = false; "
        "document.getElementById('probe').replaceChildren()"
    )
    expect(trigger).to_be_disabled()
    expect(trigger).to_contain_text("暂无可选项")
    page.close()


def test_empty_student_and_failed_request_are_visible(workspace_browser):
    from playwright.sync_api import expect

    browser, root = workspace_browser
    page = browser.new_page()
    page.goto(root + "/?page=grades")
    login_page(page, "student-b", "student-pass")
    expect(page.locator("#advice-generate")).to_be_disabled()
    expect(page.locator("#advice-status")).to_contain_text("请先由教师导入")
    navigate(page, "错题本")
    expect(page.locator("#notes-status")).to_contain_text("还没有符合条件")
    page.route(
        "**/api/v1/learning/notes?*",
        lambda route: route.fulfill(
            status=503,
            content_type="application/json",
            body='{"code":1500,"message":"模拟依赖不可达","data":null}',
        ),
    )
    choose_option(page.locator("#notes-subject"), "数学")
    expect(page.locator("#notes-status")).to_contain_text("模拟依赖不可达")
    page.close()


def test_stream_does_not_pull_reader_from_older_content(workspace_browser, app, monkeypatch):
    import queue
    from threading import Event

    from playwright.sync_api import expect

    from campusclaw import streaming

    release = Event()

    class Source:
        usage = None

        def __init__(self):
            self.phase = 0

        def next(self, timeout):
            if self.phase == 0:
                self.phase = 1
                return {"kind": "hint", "text": "先整理已知条件。\n" * 60, "references": []}
            if self.phase == 1:
                if not release.wait(timeout):
                    raise queue.Empty()
                self.phase = 2
                return {"kind": "hint", "text": "接着核对每一步的理由。", "references": []}
            return None

        def close(self):
            release.set()

    app.config["GLM_API_KEY"] = "model-fixture-only"
    app.config["ASSISTANT_MODE_DECIDER"] = lambda *_args: "direct"
    monkeypatch.setattr(streaming, "open_source", lambda *_args: Source())
    browser, root = workspace_browser
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    try:
        page.goto(root + "/?page=assistant")
        login_page(page, "student-a", "student-pass")
        page.get_by_role("button", name="新建会话", exact=True).click()
        page.locator("#conversation-question").fill("帮我整理一下学习方法")
        page.locator("#conversation-send").click()
        answer = page.locator('.chat-message[data-role="assistant"]').last
        expect(answer).to_contain_text("先整理已知条件")
        scroller = page.locator("#chat-scroll")
        assert scroller.evaluate("node => node.scrollHeight > node.clientHeight")
        scroller.evaluate("node => node.scrollTop = 0")
        release.set()
        expect(answer).to_contain_text("接着核对每一步")
        expect(page.locator("#conversation-send")).to_be_enabled()
        assert scroller.evaluate("node => node.scrollTop") < 40
        box = page.locator("#conversation-message").bounding_box()
        assert box and box["y"] + box["height"] <= 900
    finally:
        release.set()
        page.close()

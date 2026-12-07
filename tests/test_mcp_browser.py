from pathlib import Path
from threading import Thread

from werkzeug.serving import make_server

from tests.test_guided_assistant_http import login_page, swagger_try
from tests.ui_support import choose_option


def test_mcp_teacher_ui_and_swagger(app, tool_server):
    from playwright.sync_api import expect, sync_playwright

    http = make_server("127.0.0.1", 0, app, threaded=True)
    worker = Thread(target=http.serve_forever, daemon=True)
    worker.start()
    origin = f"http://127.0.0.1:{http.server_port}"
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                **({"executable_path": str(chrome)} if chrome.exists() else {})
            )
            page = browser.new_page()
            page.goto(origin + "/swagger/")
            result = swagger_try(
                page,
                "post",
                "/api/v1/auth/login",
                {
                    "username": "teacher-a",
                    "password": app.config["SEED_TEACHER_PASSWORD"],
                },
            )
            token = result.json()["data"]["token"]
            page.evaluate("(token) => ui.preauthorizeApiKey('bearerAuth', token)", token)
            base = "/api/v1/mcp/servers"
            registered = swagger_try(
                page, "post", base, {"name": "campus-tools", "base_url": app.config["MCP_BASE_URL"]}
            )
            assert registered.status == 201
            params = {"server_id": str(registered.json()["data"]["id"])}
            connected = swagger_try(page, "post", base + "/{server_id}/connect", parameters=params)
            assert connected.json()["data"]["connected"] is True
            catalog = swagger_try(page, "get", base + "/{server_id}/tools", parameters=params)
            assert len(catalog.json()["data"]["items"]) == 2
            saved = swagger_try(
                page,
                "post",
                "/api/v1/skills",
                {
                    "name": "工具引导",
                    "instructions": "从公式推导入手",
                    "tools": ["knowledge_search", "formula_hint@campus-tools"],
                },
            )
            assert saved.status == 201
            skill_id = str(saved.json()["data"]["id"])
            page.goto(origin + "/")
            login_page(page, "teacher-a", app.config["SEED_TEACHER_PASSWORD"])
            page.get_by_role("link", name="解题助手").click()
            page.locator("#guidance-settings summary").click()
            expect(page.locator("#mcp-servers")).to_contain_text("formula_hint")
            choose_option(page.locator("#skill-edit"), skill_id)
            expect(page.locator('input[value="formula_hint@campus-tools"]')).to_be_checked()
            page.locator("#mcp-servers button").click()
            expect(page.locator("#mcp-servers")).to_contain_text("未连接")
            assert app.config["MCP_AUTH_TOKEN"] not in page.content()
            browser.close()
    finally:
        http.shutdown()
        http.server_close()
        worker.join()

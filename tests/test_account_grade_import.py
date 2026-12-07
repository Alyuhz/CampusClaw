import pytest
from playwright.sync_api import expect

from tests.test_guided_assistant_http import login_page
from tests.test_red_workspace import workspace_browser as base_browser
from tests.ui_support import choose_option


@pytest.fixture()
def account_browser(app):
    yield from base_browser.__wrapped__(app)


def test_direct_account_import_is_visible_after_switching_login(account_browser):
    browser, root = account_browser
    page = browser.new_page()
    page.goto(root + "/?page=grades")
    login_page(page, "teacher-a", "teacher-pass")
    page.locator("#grades-import-panel summary").click()
    expect(page.locator("#grades-format")).to_have_value("account")
    expect(page.locator("#grades-bind")).to_be_hidden()
    form = page.locator("#grades-import")
    form.locator("[name=title]").fill("直接账号导入")
    form.locator("[name=year]").fill("2026")
    choose_option(form.locator("[name=semester]"), "2")
    form.locator("[name=file]").set_input_files(
        {
            "name": "accounts.csv",
            "mimeType": "text/csv",
            "buffer": "账号,数学,英语\nstudent-a,128,119\n".encode(),
        }
    )
    form.get_by_role("button", name="导入并保存成绩").click()
    expect(page.locator("#grades-import-status")).to_contain_text("已保存 1 名学生的 2 条成绩")
    expect(page.locator("#grades-batch-preview")).to_be_hidden()
    page.locator("#logout").click()
    login_page(page, "student-a", "student-pass")
    expect(page.locator("#grades-table")).to_contain_text("直接账号导入")
    expect(page.locator("#grades-table")).to_contain_text("128/150")
    page.reload()
    login_page(page, "student-a", "student-pass")
    expect(page.locator("#grades-table")).to_contain_text("直接账号导入")
    page.close()

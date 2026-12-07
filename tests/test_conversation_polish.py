import pytest
from playwright.sync_api import expect

from tests.test_guided_assistant_http import login_page
from tests.test_red_workspace import workspace_browser as base_browser
from tests.ui_support import navigate


@pytest.fixture()
def polish_browser(app):
    yield from base_browser.__wrapped__(app)


def test_rename_in_list_persists_and_can_cancel(polish_browser):
    browser, root = polish_browser
    page = browser.new_page()
    page.goto(root + "/?page=assistant")
    login_page(page, "student-a", "student-pass")
    page.get_by_role("button", name="新建会话", exact=True).click()
    current = page.locator("#conversation-list [aria-current=true]")
    expect(current).to_be_visible()
    cid = current.get_attribute("data-id")
    row = current.locator("xpath=..")
    row.get_by_role("button", name="重命名会话：解题会话", exact=True).click()
    page.locator("#conversation-title").fill("  数学与英语复习  ")
    page.locator("#conversation-title").press("Enter")
    expect(page.locator("#conversation-rename-form")).to_be_hidden()
    expect(current).to_have_text("数学与英语复习")
    row.get_by_role("button", name="重命名会话：数学与英语复习", exact=True).click()
    page.locator("#conversation-title").fill("不要保存")
    page.locator("#conversation-title").press("Escape")
    expect(current).to_have_text("数学与英语复习")
    page.reload()
    login_page(page, "student-a", "student-pass")
    saved = page.locator(f'#conversation-list [data-id="{cid}"]')
    expect(saved).to_have_text("数学与英语复习")
    saved.locator("xpath=..").get_by_role("button", name="重命名会话：数学与英语复习").click()
    page.locator("#conversation-title").fill("<script>展示为文字</script>")
    page.locator("#conversation-rename-save").click()
    expect(saved).to_have_text("<script>展示为文字</script>")
    assert page.locator("#conversation-list script").count() == 0
    page.close()


def test_disclosure_animation_reversal_and_reduced_motion(polish_browser):
    browser, root = polish_browser
    page = browser.new_page()
    page.goto(root + "/?page=assistant")
    login_page(page, "teacher-a", "teacher-pass")
    details = page.locator("#guidance-settings")
    summary = details.locator("summary")
    summary.click()
    expect(details).to_have_attribute("open", "")
    expect(page.locator("#class-prompt")).to_be_visible()
    page.wait_for_function(
        "document.getElementById('guidance-settings').getAnimations({subtree:true}).length === 0"
    )
    summary.dispatch_event("click")
    summary.dispatch_event("click")
    page.wait_for_function(
        "document.getElementById('guidance-settings').getAnimations({subtree:true}).length === 0"
    )
    expect(details).to_have_attribute("open", "")
    summary.click()
    expect(details).not_to_have_attribute("open", "")
    page.emulate_media(reduced_motion="reduce")
    summary.click()
    expect(page.locator("#class-prompt")).to_be_visible()
    assert details.evaluate("node => node.getAnimations({subtree:true}).length") == 0
    navigate(page, "成绩")
    trigger = page.locator("#grades-subject").locator("xpath=..").locator(".select-trigger")
    trigger.click()
    menu = page.locator("#" + trigger.get_attribute("aria-controls"))
    expect(menu).to_be_visible()
    assert menu.evaluate("node => node.getAnimations().length") == 0
    page.keyboard.press("Escape")
    page.close()

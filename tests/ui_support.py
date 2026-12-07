def choose_option(select, value=None, label=None):
    """Operate the visible custom control, never the hidden native field."""
    from playwright.sync_api import expect

    trigger = select.locator("xpath=..").locator(".select-trigger")
    expect(trigger).to_be_enabled()
    if label is None:
        label = select.locator("option").evaluate_all(
            "(options, value) => options.find(option => option.value === value)?.textContent",
            str(value),
        )
    assert label is not None
    trigger.click()
    menu = select.page.locator("#" + trigger.get_attribute("aria-controls"))
    menu.get_by_role("option", name=label, exact=True).click()


def navigate(page, name):
    if page.locator("#nav-toggle").is_visible():
        page.locator("#nav-toggle").click()
    page.get_by_role("link", name=name, exact=True).click()

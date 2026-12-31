from playwright.sync_api import Page, expect


def test_conversion_error_is_shown(page: Page, server):
    """
    HTMX ignores error responses unless told otherwise.
    """
    page.goto(server.url)
    page.click("#text-tab")
    page.fill('textarea[name="content"]', "column1,column2\nvalue1,value2")
    page.click("#convert-button")
    expect(page.locator("#result .alert-danger")).to_contain_text("Couldn't recognise the input format")

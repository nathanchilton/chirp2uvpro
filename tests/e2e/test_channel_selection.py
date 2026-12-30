import re

from playwright.sync_api import Page, expect

from tests.e2e.test_conversion_flow import BASE_URL, server


def test_choose_channels_from_a_long_upload(page: Page):
    page.on("dialog", lambda dialog: dialog.dismiss())
    rows = "".join(f'{i},"CH, {i}",146.52\r\n' for i in range(1, 32))
    page.goto(BASE_URL)
    page.set_input_files("#file-input", {
        "name": "long.csv", "mimeType": "text/csv", "buffer": ("Location,Name,Frequency\r\n" + rows).encode(),
    })
    page.click("#upload-button")

    expect(page.get_by_role("link", name="Download Group")).to_have_count(2)
    expect(page.locator("#selection-count")).to_have_text("31 of 31 selected")

    # A result which doesn't match the selection can't be downloaded
    page.get_by_label("Channel 1 CH, 1", exact=True).uncheck()
    expect(page.locator("#selection-count")).to_have_text("30 of 31 selected")
    expect(page.locator("#conversion-output")).to_be_hidden()
    expect(page.locator("#selection-changed")).to_be_visible()
    assert page.locator("#select-all").evaluate("box => box.indeterminate")

    page.click("#convert-selected")
    expect(page.get_by_role("link", name="Download Converted File")).to_be_visible()
    expect(page.locator("#converted-output")).to_have_value(re.compile(r'\n"CH, 2",[\s\S]*\n"CH, 31",'))
    expect(page.get_by_label("Channel 1 CH, 1", exact=True)).not_to_be_checked()
    with page.expect_download() as download:
        page.get_by_role("link", name="Download Converted File").click()
    with open(download.value.path()) as f:
        assert len(f.read().splitlines()) == 31

    # Select all, then none
    page.locator("#select-all").check()
    expect(page.locator("#selection-count")).to_have_text("31 of 31 selected")
    page.locator("#select-all").uncheck()
    expect(page.locator("#selection-count")).to_have_text("0 of 31 selected")
    expect(page.locator("#convert-selected")).to_be_disabled()

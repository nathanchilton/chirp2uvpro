import pytest
import sqlite3
from playwright.sync_api import Page, expect

def test_database_persistence_file_upload(page: Page, server, clear_db, tmp_path):
    """
    Test case: File upload -> database entry
    """
    # 1. Prepare a dummy CSV file
    test_file_path = str(tmp_path / "test_upload.csv")
    with open(test_file_path, "w") as f:
        f.write("Location,Name,Frequency\n1,Test,146.52")

    # 2. Perform upload via Playwright
    page.goto(server.url)
    page.click('button[id="upload-tab"]')
    # Wait for the upload content to load via hx-get
    expect(page.locator("#upload-content")).to_contain_text("Select CSV file")
    page.set_input_files('input[type="file"]', test_file_path)
    page.click('button[id="upload-button"]')
    # Wait for the upload to complete and result to be displayed
    expect(page.locator("#result")).to_contain_text("successfully")
    
    # 3. Verify database entry
    conn = sqlite3.connect(server.db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT count(*) FROM conversion_history WHERE input_filename LIKE '%test_upload.csv%'")
    count = cursor.fetchone()[0]
    conn.close()

    assert count == 1, f"Expected 1 database entry for file upload, found {count}"

def test_database_persistence_text_paste(page: Page, server, clear_db):
    """
    Test case: Text paste -> database 
    """
    # 1. Perform paste via Playwright
    page.goto(server.url)
    page.click("#text-tab")
    csv_content = "Location,Name,Frequency\n1,Test,146.52"
    page.fill('textarea[name="content"]', csv_content)
    page.click('button[id="convert-button"]')
    # Wait for the paste to complete and result to be displayed
    expect(page.locator("#result")).to_contain_text("converted successfully!", timeout=10000)

    # 2. Verify database entry
    conn = sqlite3.connect(server.db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT count(*) FROM conversion_history WHERE input_filename = 'pasted_content'")
    count = cursor.fetchone()[0]
    conn.close()

    assert count == 1, f"Expected 1 database entry for text paste, found {count}"

from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", headless=False)
    print("Launched Chrome version:", browser.version)
    page = browser.new_page()
    page.goto("https://example.com")
    print("Page title:", page.title())
    visible_text = page.locator("body").inner_text()
    print("Visible page text:", visible_text)
    expected_text = "This domain is for use in documentation examples without needing permission."
    assert expected_text in visible_text, (
        f"Expected {expected_text!r} in visible text, got {visible_text!r}"
    )
    browser.close()

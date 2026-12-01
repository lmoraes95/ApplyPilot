from playwright.sync_api import sync_playwright
#.\.venv\Scripts\python.exe observe.py

def capture_page(url, screenshot_path):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(url)
        page.screenshot(path=screenshot_path)
        browser.close()

if __name__ == "__main__":
    capture_page("https://example.com","artifacts/second_observation.png")

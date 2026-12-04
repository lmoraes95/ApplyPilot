import sys
from playwright.sync_api import sync_playwright, expect
from mapper import choose_option_number
from combobox import open_combobox_popup

url, question, fact = sys.argv[1:]

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=False)
    try:
        page = browser.new_page()
        page.on("pageerror", lambda error: print("Page error:", error))
        page.goto(url)

        combo = page.get_by_role("combobox", name=question, exact=True)
        control, popup = open_combobox_popup(page, combo)
        options = popup.get_by_role("option")
        labels = options.all_inner_texts()
        number = choose_option_number(question, labels, fact)

        if number is None:
            print("No supported choice for this fact.")
        else:
            label = labels[number - 1]
            print(f"Proposed answer: {label}")
            print(f"Supported by: {fact}")

            confirm = input("Select this answer? [y/N]: ")
            if confirm.strip().lower() == "y":
                selected = popup.get_by_role("option", name=label, exact=True)
                expect(selected).to_have_count(1)
                selected.click()

                expect(combo).to_have_attribute("aria-expanded", "false")
                expect(control.get_by_text(label, exact=True)).to_be_visible()
                print(f"{question} -> {label}: selected and verified")
    finally:
        browser.close()
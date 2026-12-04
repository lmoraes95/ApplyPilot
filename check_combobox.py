import sys
from playwright.sync_api import sync_playwright, expect
from mapper import choose_option_number

url, question, fact = sys.argv[1:]

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=False)
    try:
        page = browser.new_page()
        page.on("pageerror", lambda error: print("Page error:", error))
        page.goto(url)

        combo = page.get_by_role("combobox", name=question, exact=True)
        control = page.locator(".select__control").filter(has=combo)
        toggle = control.get_by_role("button", name="Toggle flyout", exact=True)
        expect(toggle).to_have_count(1)

        for attempt in (1, 2):
            if combo.get_attribute("aria-expanded") == "true":
                break

            print(f"Click attempt {attempt}")
            toggle.click()

            try:
                expect(combo).to_have_attribute("aria-expanded", "true", timeout=5000)
                break
            except AssertionError:
                print("Expanded after waiting:", combo.get_attribute("aria-expanded"))

        popup_id = combo.get_attribute("aria-controls")
        print("Popup ID:", popup_id)

        if combo.get_attribute("aria-expanded") == "true" and popup_id:
            options = page.locator(f'[id="{popup_id}"]').get_by_role("option")
            expect(options.first).to_be_visible()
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
                    selected = popup_option = page.locator(
                        f'[id="{popup_id}"]'
                    ).get_by_role("option", name=label, exact=True)
                    expect(selected).to_have_count(1)
                    selected.click()

                    expect(combo).to_have_attribute("aria-expanded", "false")
                    expect(control.get_by_text(label, exact=True)).to_be_visible()
                    print(f"{question} -> {label}: selected and verified")
    finally:
        browser.close()
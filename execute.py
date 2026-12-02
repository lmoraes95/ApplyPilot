import json

from playwright.sync_api import sync_playwright


# Load the generated answer.
with open(
    "data/private/review_report.json",
    "r",
    encoding="utf-8"
) as file:
    report = json.load(file)


# Load the application URL captured by the observer.
with open(
    "artifacts/obie_observation.json",
    "r",
    encoding="utf-8"
) as file:
    application_observation = json.load(file)


# Check the draft before opening the browser.
if report["status"] != "needs_review":
    raise ValueError("The draft has not passed the preparation checks.")

answer = report["answer"]

if not isinstance(answer, str) or answer.strip() == "":
    raise ValueError("The report must contain a nonempty answer.")


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=False)
    page = browser.new_page()

    try:
        page.goto(application_observation["url"])

        page.get_by_text(
            report["question"],
            exact=False
        ).wait_for(state="visible")

        target = page.locator("textarea")
        target.first.wait_for(state="visible")

        if target.count() != 1:
            raise ValueError(
                "Expected one textarea; cannot choose safely."
            )

        target.fill(answer)

        actual_value = target.input_value()

        if actual_value == answer:
            print("Generated answer entered successfully.")
        else:
            raise ValueError("The entered value does not match the generated answer.")

        page.screenshot(
            path="data/private/filled_application.png",
            full_page=True
        )

    finally:
        browser.close()
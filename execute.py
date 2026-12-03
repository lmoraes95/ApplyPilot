import json
from pathlib import Path
from playwright.sync_api import sync_playwright


# Load the generated answer.
with open("data/private/review_report.json","r",encoding="utf-8") as file:
    report = json.load(file)


# Load the application URL captured by the observer.
with open("artifacts/obie_observation.json","r",encoding="utf-8") as file:
    application_observation = json.load(file)

with open("data/private/profile.json","r",encoding="utf-8") as file:
    profile = json.load(file)

project_dir = Path(__file__).resolve().parent
resume_path = project_dir / profile["resume_path"]

if not resume_path.is_file():
    raise FileNotFoundError(
        f"Resume file not found: {resume_path}"
    )


# Check the draft before opening the browser.
if report["status"] != "needs_review":
    raise ValueError("The draft has not passed the preparation checks.")

draft_answer = report["answer"]

if not isinstance(draft_answer, str) or draft_answer.strip() == "":
    raise ValueError("The report must contain a nonempty answer.")

execution_results = []

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=False)
    page = browser.new_page()

    try:
        page.goto(application_observation["url"])
        page.get_by_role(
            "textbox",
            name="First name",
            exact=True
        ).wait_for(state="visible")

        resume_target = page.get_by_test_id("input-resume")
        resume_target.set_input_files(str(resume_path))

        upload_message = (
            f"File {resume_path.name} uploaded successfully"
        )

        page.get_by_role("status").filter(
            has_text=upload_message
        ).wait_for(state="visible", timeout=60000)

        print("Résumé upload confirmed.")

        page.get_by_role("status").filter(
            has_text="Résumé parsing was successful."
        ).wait_for(state="visible", timeout=60000)

        print("Résumé parsing confirmed.")

        execution_results.append({
            "field": "Résumé",
            "status": "uploaded_and_parsed",
            "filename": resume_path.name
        })

        profile_fields = [
            {"label": "First name", "profile_key": "first_name"},
            {"label": "Last name", "profile_key": "last_name"},
            {"label": "Email", "profile_key": "email"},
            {"label": "LinkedIn Link", "profile_key": "linkedin_url"}
        ]

        for field in profile_fields:
            profile_value = profile[field["profile_key"]]

            profile_target = page.get_by_role(
                "textbox",
                name=field["label"],
                exact=True
            )

            profile_target.fill(profile_value)
            actual_value = profile_target.input_value()

            if actual_value != profile_value:
                raise ValueError(
                    f"Value mismatch for {field['label']}"
                )

            print(f"{field['label']}: verified")

            execution_results.append({
                "field": field["label"],
                "status": "matched",
                "expected_value": profile_value,
                "actual_value": actual_value
            })

        location_target = page.get_by_role(
            "textbox",
            name="Location",
            exact=True
        )

        location_target.fill(profile["location_search"])

        location_options = page.get_by_role(
            "listbox",
            name="Location",
            exact=True
        )

        selected_option = location_options.get_by_role(
            "option",
            name=profile["location_option"],
            exact=True
        )

        selected_option.click()

        location_options.wait_for(state="hidden")

        actual_location = location_target.input_value()
        print("Location after selection:", actual_location)

        if actual_location != profile["location_option"]:
            raise ValueError(
                f"Location value differs from the expected label: "
                f"{actual_location!r}"
            )

        execution_results.append({
            "field": "Location",
            "status": "matched",
            "expected_value": profile["location_option"],
            "actual_value": actual_location
        })

        print("Location: verified")

        sponsorship_target = page.get_by_role(
            "combobox",
            name="Select",
            exact=True
        )

        sponsorship_target.click()

        input(
            "Wait for the sponsorship options to appear, "
            "then press Enter here without selecting one..."
        )

        print("\n--- Sponsorship dropdown options ---")
        print(page.locator("body").aria_snapshot())

        page.get_by_text(
            report["question"],
            exact=False
        ).wait_for(state="visible")

        draft_target = page.locator("textarea")
        draft_target.first.wait_for(state="visible")

        if draft_target.count() != 1:
            raise ValueError(
                "Expected one textarea; cannot choose safely."
            )

        draft_target.fill(draft_answer)
        actual_value = draft_target.input_value()

        if actual_value != draft_answer:
            raise ValueError(
                "The entered value does not match the generated answer."
            )

        print("Generated answer entered successfully.")

        execution_results.append({
            "field": report["question"],
            "status": "matched",
            "expected_value": draft_answer,
            "actual_value": actual_value
        })

        page.screenshot(
            path="data/private/filled_application.png",
            full_page=True
        )
        with open("data/private/execution_report.json","w",encoding="utf-8") as file:
            json.dump(execution_results,file,indent=2,ensure_ascii=False)

    finally:
        browser.close()
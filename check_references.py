from pathlib import Path
from playwright.sync_api import sync_playwright

from observe import observe_page, resolve_target


def expect_rejection(observation, registry, reference, description):
    try:
        resolve_target(observation, registry, reference)
    except ValueError as error:
        print(f"PASS — {description}: {error}")
    else:
        raise AssertionError(
            f"FAIL — {description}: reference was accepted"
        )


practice_path = (
    Path(__file__).resolve().parent
    / "practice"
    / "application.html"
)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)

    try:
        page = browser.new_page()
        page.goto(practice_path.as_uri())

        first_observation, first_registry = observe_page(page)

        if not first_observation["fields"]:
            raise AssertionError("The test form has no controls.")

        first_ref = first_observation["fields"][0]["control_ref"]

        resolve_target(
            first_observation,
            first_registry,
            first_ref
        )
        print("PASS — current reference accepted")

        invented_ref = (
            first_observation["observation_id"]
            + "_control_missing"
        )

        expect_rejection(
            first_observation,
            first_registry,
            invented_ref,
            "invented reference rejected"
        )

        second_observation, second_registry = observe_page(page)

        expect_rejection(
            second_observation,
            second_registry,
            first_ref,
            "previous observation reference rejected"
        )

        expect_rejection(
            first_observation,
            first_registry,
            first_ref,
            "old locator rejected after controls were retagged"
        )

    finally:
        browser.close()
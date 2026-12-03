import sys

from playwright.sync_api import sync_playwright

from observe import observe_page, resolve_target
from mapper import get_mapping_candidates, map_profile_fields


def preview_live_mapping(url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)

        try:
            page = browser.new_page()
            page.goto(url)

            page.get_by_role("textbox").first.wait_for(
                state="visible"
            )

            # Observe this browser page and keep its live registry.
            observation, target_registry = observe_page(page)

            candidates = get_mapping_candidates(observation)
            print("Candidate controls:", len(candidates))

            if not candidates:
                raise ValueError("No eligible text controls found.")

            # Ask the model to classify these observed controls.
            plan = map_profile_fields(candidates)

            matched_count = 0

            for mapping in plan.mappings:
                if mapping.profile_key == "unmapped":
                    continue

                # Resolve the reference against this same observation.
                target = resolve_target(
                    observation,
                    target_registry,
                    mapping.control_ref
                )

                if not target.is_visible() or not target.is_enabled():
                    raise ValueError(
                        "Control availability changed; observe again."
                    )

                print(
                    f"{mapping.profile_key} -> "
                    f"{mapping.control_ref}: live target found"
                )

                matched_count += 1

            print("Resolved mappings:", matched_count)

        finally:
            browser.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python live_map.py application_url")

    preview_live_mapping(sys.argv[1])
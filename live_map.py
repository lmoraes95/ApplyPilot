import sys
from playwright.sync_api import sync_playwright
from observe import observe_page, resolve_target
from mapper import get_mapping_candidates, map_profile_fields, plan_radio_choice
import json
from pathlib import Path

def preview_radio_choices(fields, fact):
    groups = {}

    for field in fields:
        if field["type"] != "radio" or not field["visible"] or not field["enabled"]:
            continue

        question = field.get("group_question")
        if not question:
            continue

        group_key = (field["name"], question)
        groups.setdefault(group_key, []).append(field)

    proposals = []

    for (_, question), options in groups.items():
        selected_ref = plan_radio_choice(question, options, fact)

        if selected_ref is None:
            print(f"{question} -> needs_input")
            continue

        for option in options:
            if option["control_ref"] == selected_ref:
                print(f"{question} -> proposed: {option['label']}")
                proposals.append((question, option["label"], selected_ref))
                break
    return proposals

def preview_live_mapping(url,report_path=None):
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
            visible_fields = [
                field for field in observation["fields"]
                if field["visible"] and field["enabled"]
            ]

            print("Visible controls:", len(visible_fields))

            for field in visible_fields:
                print(
                    field["control_ref"].split("_")[-1],
                    field["tag"],
                    field["type"],
                    f"label={field['label']!r}",
                    f"placeholder={field['placeholder']!r}",
                    f"accessibility={field['accessibility']!r}"
                )
            for field in observation["fields"]:
                if field["tag"] == "textarea" and field["visible"]:
                    print("Textarea:", field["control_ref"])
                    print("Nearby text:", field["nearby_text"])

            candidates = get_mapping_candidates(observation)
            print("Candidate controls:", len(candidates))

            if not candidates:
                raise ValueError("No eligible text controls found.")

            # Ask the model to classify these observed controls.
            plan = map_profile_fields(candidates)

            profile_path = (
                Path(__file__).resolve().parent
                / "data/private/profile.json"
            )

            with open(profile_path, "r", encoding="utf-8") as file:
                profile = json.load(file)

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
                value = profile.get(mapping.profile_key)

                if not isinstance(value, str) or not value.strip():
                    print(f"{mapping.profile_key}: no profile value; skipped")
                    continue

                target.fill(value)

                if target.input_value() != value:
                    raise ValueError(
                        f"Filled value did not match for "
                        f"{mapping.profile_key}"
                    )

                print(f"{mapping.profile_key}: filled and verified")
                matched_count += 1

            print("Resolved mappings:", matched_count)
            fact = input("Fact for this application (Enter to skip): ").strip()
            if fact:
                proposals = preview_radio_choices(observation["fields"], fact)

                if len(proposals) == 1:
                    question, label, control_ref = proposals[0]
                    confirm = input(
                        f"Select '{label}' for '{question}'? [y/N]: "
                    ).strip().lower()

                    if confirm == "y":
                        target = resolve_target(
                            observation, target_registry, control_ref
                        )
                        target.check()

                        if not target.is_checked():
                            raise ValueError(f"Radio selection failed: {question}")

                        print(f"{question} -> {label}: selected and verified")
            if report_path is not None:
                with open(report_path, "r", encoding="utf-8") as file:
                    report = json.load(file)

                question = report.get("question")
                answer = report.get("answer")

                if report.get("status") != "needs_review":
                    raise ValueError("Draft is not ready for review.")

                if not isinstance(question, str) or not question.strip():
                    raise ValueError("Draft question is missing.")

                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError("Draft answer is missing.")

                matches = []

                for field in observation["fields"]:
                    if (
                        field["tag"] != "textarea"
                        or not field["visible"]
                        or not field["enabled"]
                    ):
                        continue

                    for nearby_text in field["nearby_text"]:
                        if nearby_text.strip() == question.strip():
                            matches.append(field)
                            break

                if len(matches) != 1:
                    raise ValueError(
                        f"Expected one textarea for the question; "
                        f"found {len(matches)}."
                    )

                draft_target = resolve_target(
                    observation,
                    target_registry,
                    matches[0]["control_ref"]
                )

                draft_target.fill(answer)

                if draft_target.input_value() != answer:
                    raise ValueError("Draft answer did not match after filling.")

                print("Draft answer: filled and verified")

        finally:
            browser.close()


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit(
            "Usage: python live_map.py application_url [report_path]"
        )

    report_path = sys.argv[2] if len(sys.argv) == 3 else None
    preview_live_mapping(sys.argv[1], report_path)
from playwright.sync_api import sync_playwright
from pathlib import Path
from uuid import uuid4
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
import json

class ObservationChangedError(ValueError):
    pass

def observe_fields(page, observation_id):
    control_selector = 'input, textarea, select, [role="combobox"]'
    fields = page.locator(control_selector)
    field_inventory = []
    target_registry = {}
    

    control_refs = fields.evaluate_all(
        """
        (elements, observationId) => {
            return elements.map((element, index) => {
                const reference = observationId + "_control_" + index;
                element.setAttribute("data-applypilot-ref", reference);
                return reference;
            });
        }
        """,
        observation_id
    )

    for control_ref in control_refs:
        field = page.locator(
            f'[data-applypilot-ref="{control_ref}"]'
        )

        match_count = field.count()

        if match_count != 1:
            print("Observation interrupted.")
            print("Control reference:", control_ref)
            print("Matching elements:", match_count)
            print("Controls initially discovered:", len(control_refs))
            print(
                "Controls currently on the page:",
                fields.count()
            )

            raise ObservationChangedError(
                f"Expected one control for {control_ref}; "
                f"found {match_count}."
                )
        field_info = {
            "control_ref": control_ref,
            "name": field.get_attribute("name"),
            "id": field.get_attribute("id"),
                        "type": field.evaluate("""
                (element) => {
                    if (element.tagName.toLowerCase() === "input") {
                        return element.type;
                    }
                    return null;
                }
            """),
            "placeholder": field.get_attribute("placeholder"),
            "tag": field.evaluate("(element) => element.tagName.toLowerCase()"),
            "accessibility": field.aria_snapshot(),
            "role_attribute": field.get_attribute("role"),
            "autocomplete": field.get_attribute("autocomplete"),
            "aria_autocomplete": field.get_attribute("aria-autocomplete"),
            "aria_haspopup": field.get_attribute("aria-haspopup"),
            "list_attribute": field.get_attribute("list"),
            "visible": field.is_visible(),
            "enabled": field.is_enabled(),
            "required": field.evaluate("""
                element => element.required === true
                    || element.getAttribute("aria-required") === "true"
            """),
            "label": field.evaluate("""
            (element) => {
                const labels = Array.from(element.labels || []);
                return labels.map(label => label.textContent.trim()).join(" ");
                }
            """)
           }

        field_info["nearby_text"] = []

        if field_info["tag"] == "textarea" and field_info["visible"]:
            field_info["nearby_text"] = field.evaluate("""
                (element) => {
                    const results = [];
                    let container = element.parentElement;

                    for (
                        let depth = 1;
                        container && depth <= 4;
                        depth++, container = container.parentElement
                    ) {
                        const text = (container.innerText || "").trim();

                        if (
                            text &&
                            text.length <= 400 &&
                            !results.includes(text)
                        ) {
                            results.push(text);
                        }
                    }

                    return results;
                }
            """)

        elif field_info["type"] == "file":
            field_info["nearby_text"] = field.evaluate(r"""
                input => {
                    const snippets = [];
                    for (let node = input.parentElement; node; node = node.parentElement) {
                        if (node.querySelectorAll('input[type="file"]').length > 1) break;

                        const text = (node.innerText || '').trim().replace(/\s+/g, ' ');
                        if (text && text.length <= 400 && !snippets.includes(text)) {
                            snippets.push(text);
                        }
                    }
                    return snippets;
                }
            """)

            #we need to also label all fields from dropdown menus
        field_info["options"] = []
        if field_info["tag"] == "select":
            for option in field.locator("option").all():
                option_info = {
                    "value":option.get_attribute("value"),
                    "text":option.inner_text()

                }
                field_info["options"].append(option_info)

        if field_info["type"] in ("radio", "checkbox"):
            field_info["group_question"] = field.evaluate("""
                (element) => {
                    const group = element.closest("fieldset");
                    if (!group) return null;

                    const legend = group.querySelector(":scope > legend");
                    return legend?.innerText.trim() || null;
                }
            """)

        if field_info["type"] == "checkbox":
            field_info["fieldset_index"] = field.evaluate("""
                (element) => {
                    const fieldset = element.closest("fieldset");
                    const fieldsets = element.ownerDocument.querySelectorAll("fieldset");
                    return Array.from(fieldsets).indexOf(fieldset);
                }
            """)

        if field_info["role_attribute"] == "combobox" and field_info["tag"] == "div":
            field_info["required"] = (
                bool(field_info.get("required"))
                or field.get_attribute("aria-required") == "true"
            )

            if not field_info["label"]:
                field_info["label"] = field.evaluate("""
                    combo => {
                        const ids = (combo.getAttribute('aria-labelledby') || '')
                            .split(/\\s+/).filter(Boolean);
                        const linked = ids.map(id => document.getElementById(id)?.textContent || '')
                            .join(' ').trim();
                        if (linked) return linked;

                        for (let box = combo.parentElement; box; box = box.parentElement) {
                            if (box.matches('form, body')) break;
                            if (box.querySelectorAll(
                                'input:not([type="hidden"]), textarea, select, [role="combobox"]'
                            ).length !== 1) break;

                            const prompts = [...box.querySelectorAll('label, legend, p')]
                                .filter(el => !combo.contains(el) && el.innerText.trim());
                            if (prompts.length === 1) return prompts[0].innerText.trim();
                        }
                        return '';
                    }
                """)

        field_inventory.append(field_info)
        target_registry[control_ref] = field

    return field_inventory, target_registry

def observe_page(page, max_attempts=3):
    for attempt in range(1, max_attempts + 1):
        observation_id = f"obs_{uuid4().hex}"

        try:
            field_inventory, target_registry = observe_fields(
                page,
                observation_id
            )
        except (ObservationChangedError, PlaywrightTimeoutError) as error:
            print(
                f"Observation attempt {attempt}/{max_attempts} "
                f"interrupted: {error}"
            )

            if attempt == max_attempts:
                raise

            page.wait_for_timeout(500)
            continue

        observation = {
            "observation_id": observation_id,
            "url": page.url,
            "title": page.title(),
            "page_text": page.locator("body").inner_text(),
            "accessibility": page.locator("body").aria_snapshot(),
            "fields": field_inventory
        }

        return observation, target_registry

def resolve_target(observation, target_registry, control_ref):
    expected_prefix = (
        observation["observation_id"] + "_control_"
    )

    if not isinstance(control_ref, str):
        raise ValueError("Control reference must be a string.")

    if not control_ref.startswith(expected_prefix):
        raise ValueError(
            "Control reference belongs to a different observation."
        )

    if control_ref not in target_registry:
        raise ValueError("Unknown control reference.")

    target = target_registry[control_ref]

    if target.count() != 1:
        raise ValueError(
            "Control is missing or ambiguous; observe the page again."
        )

    return target

def inspect_page(
    url,
    screenshot_path,
    observation_path,
    ready_role="textbox"
):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)

        try:
            page = browser.new_page()
            page.goto(url)

            page.get_by_role(ready_role).first.wait_for(
                state="visible"
            )

            observation, target_registry = observe_page(page)

            for field_info in observation["fields"]:
                resolve_target(
                    observation,
                    target_registry,
                    field_info["control_ref"]
                )

            print(
                "Registered controls:",
                len(target_registry)
            )

            print("Page:", observation["title"])
            print("Fields found:", len(observation["fields"]))

            project_dir = Path(__file__).resolve().parent
            output_path = project_dir / observation_path

            output_path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            with open(
                output_path,
                "w",
                encoding="utf-8"
            ) as file:
                json.dump(
                    observation,
                    file,
                    indent=2,
                    ensure_ascii=False
                )

            print("Saved observation to:", output_path)
            print("Observation ID:", observation["observation_id"])

            screenshot_output = project_dir / screenshot_path
            screenshot_output.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            page.screenshot(path=str(screenshot_output))

        finally:
            browser.close()



if __name__ == "__main__":
    application_url = (
        "https://www.turnberrysolutions.com/careers/salesforce/"
        "a4cTO000002ZMfdYAG/"
        "?referrer=LinkedIn#application-form"
    )

    inspect_page(
        application_url,
        "artifacts/turnberry_page.png",
        "artifacts/turnberry_observation.json",
        ready_role="textbox"
    )
import sys
from playwright.sync_api import sync_playwright
from observe import observe_page, resolve_target
from mapper import get_mapping_candidates, map_profile_fields, plan_radio_choice
import json
from pathlib import Path
from mapper import choose_option_number
from choice_plan import build_choice_plan
from combobox import open_combobox_popup
from playwright.sync_api import expect
import argparse
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from mapper import plan_choice_from_facts,find_resume_upload
from time import monotonic, sleep
from mapper import plan_text_answer
import re
from mapper import plan_text_answer, plan_long_text_answer
import os

def dismiss_cookie_banner(page):
    button_name = os.getenv("APPLYPILOT_COOKIE_BUTTON", "").strip()
    if not button_name:
        return

    manager = page.locator("#transcend-consent-manager")
    button = manager.get_by_role("button", name=button_name, exact=True)

    try:
        button.click(timeout=2000)
        print(f"Cookie banner: clicked {button_name!r}")
    except PlaywrightTimeoutError:
        pass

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


def review_dropdown_choices(observation, target_registry, fact):
    for field in observation["fields"]:
        if field["tag"] != "select" or not field["visible"] or not field["enabled"]:
            continue

        question = field["label"]
        if not question:
            continue

        target = resolve_target(observation, target_registry, field["control_ref"])
        if target.get_attribute("multiple") is not None:
            continue

        labels = []
        for option in field["options"]:
            label = option["text"].strip()
            if label and option["value"] != "":
                labels.append(label)

        number = choose_option_number(question, labels, fact)
        if number is None:
            continue

        label = labels[number - 1]
        if labels.count(label) != 1:
            print(f"{question}: ambiguous option {label!r}; skipped")
            continue

        confirm = input(f"Select {label!r} for {question!r}? [y/N]: ")
        if confirm.strip().lower() != "y":
            continue

        target.select_option(label=label)
        actual = target.locator("option:checked").inner_text().strip()
        if actual != label:
            raise ValueError(f"{question}: expected {label!r}, read back {actual!r}")

        print(f"{question} -> {actual}: selected and verified")

def review_and_apply_choices(page, observation, target_registry, facts, *, confirm_choices=True, review=None):
    plan = build_choice_plan(observation["fields"], facts)

    supported_combos = []
    for field in observation["fields"]:
        if field["role_attribute"] != "combobox":
            continue
        if not field["visible"] or not field["enabled"]:
            continue

        ref = field["control_ref"]
        combo = resolve_target(observation, target_registry, ref)
        control = page.locator(".select__control").filter(has=combo)
        toggle = control.get_by_role("button", name="Toggle flyout", exact=True)

        is_listbox_trigger = (
            field["tag"] == "div"
            and field.get("aria_haspopup") == "listbox"
            and bool(field.get("label"))
        )
        if is_listbox_trigger or toggle.count() == 1:
            supported_combos.append(field)
            print(f"Supported combobox: {field['label']!r} -> {ref}")

    facts_by_ref = {}
    for fact in facts:
        field = preview_combobox_question(supported_combos, fact)
        if field is not None:
            facts_by_ref.setdefault(field["control_ref"], []).append(fact)

    for field in supported_combos:
        ref = field["control_ref"]
        if ref not in facts_by_ref:
            continue

        question = field["label"]
        combo = resolve_target(observation, target_registry, ref)
        apply_while_open = not confirm_choices and field["tag"] == "div"
        if apply_while_open and required_dropdown_state(combo, field) != "needs_input":
            print(f"{question} -> preserving existing answer for review")
            continue
        dismiss_cookie_banner(page)
        _, popup = open_combobox_popup(page, combo)
        try:
            if popup.get_attribute("aria-multiselectable") == "true":
                print(f"{question} -> multi-select requires review")
                continue

            labels = popup.get_by_role("option").all_inner_texts()
            decision = plan_choice_from_facts(question, labels, facts_by_ref[ref])

            if apply_while_open:
                choices = decision["choices"]
                if decision["status"] != "proposed" or len(choices) != 1:
                    print(f"{question} -> needs review: no single supported choice")
                    continue

                number, sources = next(iter(choices.items()))
                if not sources or not 1 <= number <= len(labels):
                    print(f"{question} -> needs review: unsupported choice")
                    continue

                label = labels[number - 1]
                option = popup.get_by_role("option", name=label, exact=True)
                expect(option).to_have_count(1)
                expect(option).to_be_enabled()
                try:
                    option.click(timeout=3000)
                except PlaywrightTimeoutError:
                    message = f"{question} — could not click {label!r}. Check the open tab."
                    print(f"    {message}")
                    if review is not None:
                        review["choice_conflicts"].append(message)
                    continue

                expect(combo).to_have_text(label)

                print(f"{question} -> {label}: selected and verified")
                print(f"  Supported by: {sources}")
                if review is not None:
                    review["verified"] += 1
                    if field.get("id") and question:
                        review["verified_dropdowns"][(field["id"], question)] = label
                continue
        finally:
            if combo.get_attribute("aria-expanded") == "true":
                if field["tag"] == "div":
                    try:
                        combo.click(timeout=1500)
                    except PlaywrightTimeoutError:
                        combo.press("Escape", timeout=1500)
                else:
                    combo.press("Escape")

        try:
            expect(popup).to_be_hidden(timeout=2000)
        except AssertionError:
            print(f"{question} -> needs review: option list stayed open")
            continue

        choices = [
            {"label": labels[number - 1], "control_ref": ref, "sources": sources}
            for number, sources in decision["choices"].items()
        ]
        plan.append({
            "question": question,
            "kind": "combobox",
            "status": decision["status"],
            "choices": choices,
        })

    actions = []

    for item in plan:
        question = item["question"]
        kind = item["kind"]

        if item["status"] != "proposed":
            print(f"{question} -> {item['status']}")
            continue

        choices = item["choices"]
        if not choices:
            raise ValueError(f"Proposed question has no choices: {question}")

        if kind in ("radio", "select", "combobox") and len(choices) != 1:
            raise ValueError(f"Expected one choice for: {question}")

        for choice in choices:
            print(f"{question} -> {choice['label']}")
            print(f"  Supported by: {choice['sources']}")
            actions.append((kind, question, choice))

    if not actions:
        return

    if confirm_choices:
        confirm = input(f"Apply these {len(actions)} choices? [y/N]: ")
        if confirm.strip().lower() != "y":
            return
    else:
        dropdown_actions = []
        for kind, question, choice in actions:
            if kind in ("select", "combobox", "radio") and choice["sources"]:
                dropdown_actions.append((kind, question, choice))
            else:
                print(f"{question} -> needs review: {choice['label']}")
        actions = dropdown_actions

    fields_by_ref = {field["control_ref"]: field for field in observation["fields"]}

    for kind, question, choice in actions:
        target = resolve_target(observation, target_registry, choice["control_ref"])
        label = choice["label"]
        if not confirm_choices and kind == "radio":
            group_name = target.get_attribute("name")
            if not group_name:
                print(f"{question} -> needs review: unnamed radio group")
                continue

            already_selected = target.evaluate("""
                radio => Array.from(
                    radio.getRootNode().querySelectorAll('input[type="radio"]:checked')
                ).some(other => other.name === radio.name && other.form === radio.form)
            """)
            if already_selected:
                if not target.is_checked() and review is not None:
                    review["choice_conflicts"].append(
                        f"{question} — existing selection differs from suggested {label!r}"
                    )
                continue

        if not confirm_choices and kind in ("select", "combobox"):
            field = fields_by_ref[choice["control_ref"]]
            state = required_dropdown_state(target, field)
            if state != "needs_input":
                if state == "selected" and review is not None:
                    if kind == "select":
                        current = target.locator("option:checked").evaluate(
                            "(option) => option.label"
                        )
                    else:
                        control = page.locator(".select__control").filter(has=target)
                        current = control.locator(".select__single-value").inner_text()

                    if current.strip().casefold() != label.strip().casefold():
                        question_name = question.strip().splitlines()[0]
                        review["choice_conflicts"].append(
                            f"{question_name} — form has {current!r}, fact suggests {label!r}"
                        )

                print(f"{question} -> skipped: dropdown state is {state}")
                continue

        if kind in ("radio", "checkbox"):
            target.check()
            verified = target.is_checked()

        elif kind == "select":
            if target.get_attribute("multiple") is not None:
                raise ValueError(f"Expected a single-choice dropdown: {question}")

            live_labels = target.locator("option").evaluate_all(
                "(options) => options.map(option => option.label)"
            )
            if live_labels.count(label) != 1:
                raise ValueError(f"Option missing or ambiguous: {question} -> {label}")

            target.select_option(label=label)
            actual = target.locator("option:checked").evaluate("(option) => option.label")
            verified = actual == label

        elif kind == "combobox":
            control, popup = open_combobox_popup(page, target)
            option = popup.get_by_role("option", name=label, exact=True)
            expect(option).to_have_count(1)
            option.click()

            expect(target).to_have_attribute("aria-expanded", "false")
            expect(control.get_by_text(label, exact=True)).to_be_visible()
            verified = True

        else:
            raise ValueError(f"Unsupported control kind: {kind}")

        if not verified:
            raise ValueError(f"Verification failed: {question} -> {label}")

        print(f"{question} -> {label}: selected and verified")
        if review is not None:
            review["verified"] += 1

    for kind, question, choice in actions:
        if kind == "checkbox":
            target = resolve_target(observation, target_registry, choice["control_ref"])
            if not target.is_checked():
                raise ValueError(f"Checkbox lost its selection: {choice['label']}")
            print(f"{choice['label']}: still checked after all selections")

def review_profile_mapping(candidate, key):
    question = candidate.get("label") or candidate.get("placeholder")
    if not question or not question.strip():
        return False

    print(f"\nApplication field: {question}")
    reply = input(f"Fill this field with your {key}? [y/N]: ")
    return reply.strip().lower() == "y"

def preview_combobox_question(fields, fact):
    candidates = [field for field in fields if field.get("label")]
    if not candidates:
        return

    questions = [field["label"] for field in candidates]
    number = choose_option_number(
        "Which one of these form questions does the supplied fact directly answer?",
        questions,
        fact,
    )

    if number is None:
        print("No matching combobox question.")
        return

    field = candidates[number - 1]
    question = field["label"]

    if questions.count(question) > 1:
        print(f"Ambiguous question: {question!r}")
        return

    print(f"Fact: {fact}")
    print(f"Proposed question: {question!r}")
    print(f"Control reference: {field['control_ref']}")
    print(f"Control reference: {field['control_ref']}")
    return field

def resume_upload_outcome(filename, messages):
    name = filename.casefold()
    accepted = False

    for message in messages:
        text = " ".join(message.casefold().split())

        if text.startswith(f"upload rejected: {name} "):
            return "rejected"

        if text.rstrip(".") == f"file {name} uploaded successfully":
            accepted = True

    return "accepted" if accepted else "unconfirmed"

def find_empty_text_fields(observation, registry, *, required_only=True):
    empty_fields = []

    for field in observation["fields"]:
        if not (field["visible"] and field["enabled"]):
            continue
        if required_only and not field["required"]:
            continue

        is_text_input = field["tag"] == "input" and field["type"] in (
            "text", "email", "tel", "url"
        )
        if not is_text_input and field["tag"] != "textarea":
            continue

        if field["role_attribute"] not in (None, "", "textbox"):
            continue
        if field["aria_autocomplete"] in ("list", "both") or field["list_attribute"]:
            continue

        name = field["label"] or field["placeholder"] or field["accessibility"]
        if not name or not name.strip():
            continue

        target = resolve_target(observation, registry, field["control_ref"])
        if not target.input_value().strip():
            empty_fields.append((name, field["control_ref"]))
    return empty_fields


def report_empty_required_text_fields(page, facts=(), *, confirm_text=True, review=None):
    observation, registry = observe_page(page)
    empty_fields = find_empty_text_fields(observation, registry, required_only=False)
    print(f"\nEmpty text fields to check against saved facts: {len(empty_fields)}")
    fields_by_ref = {field["control_ref"]: field for field in observation["fields"]}
    role_context = page.evaluate("""
        () => {
            const heading = document.querySelector('h1')?.innerText || '';
            for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
                let data;
                try { data = JSON.parse(script.textContent); } catch { continue; }
                const items = Array.isArray(data) ? data : [data];
                for (const item of items.flatMap(x => [x, ...(x?.['@graph'] || [])])) {
                    if (!item || ![item['@type']].flat().includes('JobPosting')) continue;
                    const doc = new DOMParser().parseFromString(item.description || '', 'text/html');
                    return [item.title, doc.body.textContent.slice(0, 3000)].filter(Boolean).join('\\n');
                }
            }
            return [document.title, heading].filter(Boolean).join('\\n');
        }
    """)
    for name, control_ref in empty_fields:
        field = fields_by_ref[control_ref]
        question = name.strip()
        is_textarea = field["tag"] == "textarea"

        if question == "- textbox":
            question = ""
            if is_textarea:
                target = resolve_target(observation, registry, control_ref)
                question = target.evaluate("""
                    el => {
                        for (let box = el.parentElement; box; box = box.parentElement) {
                            if (box.matches('form, body')) break;
                            if (box.querySelectorAll('input:not([type=hidden]), textarea, select').length !== 1) break;
                            const text = box.innerText.trim();
                            if (text.length >= 8 && text.length <= 400 && /[a-z]/i.test(text)) {
                                return text;
                            }
                        }
                        return '';
                    }
                """)

        print(f"  - {question or 'Unnamed textbox'}")
        if not question:
            print("    needs_input: could not identify the question")
            continue

        if is_textarea:
            proposal = plan_long_text_answer(question, facts, role_context)
        else:
            proposal = plan_text_answer(question, facts)
        if proposal is None:
            print("    needs_input")
            continue

        answer = proposal["answer"]
        print(f"    Proposed answer: {answer}")
        print(f"    Supported by: {proposal['source_fact']}")

        if confirm_text:
            confirm = input("Fill this textbox? [y/N]: ")
            if confirm.strip().lower() != "y":
                continue

        target = resolve_target(observation, registry, control_ref)
        if not target.is_visible() or not target.is_editable():
            print("    Skipped: field is no longer visible or editable.")
            continue
        if target.input_value().strip():
            print("    Skipped: field already has a value.")
            continue

        target.fill(answer)
        target.blur()
        if target.input_value() != answer:
            raise ValueError(f"Text answer verification failed for {name!r}.")

        print("    Text answer: filled and verified")
        if review is not None:
            review["verified"] += 1

def required_dropdown_state(target, field):
    if field["tag"] == "div" and field["role_attribute"] == "combobox":
        displayed = " ".join(target.inner_text().split()).casefold()
        if displayed in ("", "select", "select...", "select…"):
            return "needs_input"
        return "needs_review"
    if field["tag"] == "select":
        has_selection = target.evaluate("""
            select => Array.from(select.selectedOptions).some(
                option => option.value.trim() !== "" && !option.disabled
            )
        """)
        return "selected" if has_selection else "needs_input"

    # In these custom comboboxes, the selected label lives outside the search input.
    return target.evaluate("""
        input => {
            const control = input.closest(".select__control");
            if (!control) return "needs_review";

            const value = control.querySelector(
                ".select__single-value, .select__multi-value__label"
            );
            if (value && value.textContent.trim()) return "selected";

            const placeholder = control.querySelector(".select__placeholder");
            if (placeholder && !input.value) return "needs_input";

            return "needs_review";
        }
    """)


def report_remaining_required_fields(page, verified_dropdowns=None):
    observation, registry = observe_page(page)
    empty_text = find_empty_text_fields(observation, registry)
    dropdowns = []

    for field in observation["fields"]:
        if not (field["required"] and field["visible"] and field["enabled"]):
            continue

        if field["tag"] != "select" and field["role_attribute"] != "combobox":
            continue

        ref = field["control_ref"]
        target = resolve_target(observation, registry, ref)
        state = required_dropdown_state(target, field)
        key = (field.get("id"), field.get("label"))
        expected = (verified_dropdowns or {}).get(key)

        if expected is not None:
            displayed = " ".join(target.inner_text().split())
            if target.get_attribute("aria-invalid") == "true":
                state = "needs_review: form marks this answer invalid"
            elif displayed == " ".join(expected.split()):
                state = "selected"
            else:
                state = f"needs_review: expected {expected!r}, now shows {displayed!r}"
        if state != "selected":
            name = field["label"] or field["placeholder"] or "Unnamed dropdown"
            dropdowns.append((name, ref, state))

    print("\nFinal field check")
    print(f"Empty required text fields with labels or descriptions: {len(empty_text)}")
    for name, ref in empty_text:
        print(f"  - {name} [{ref}]")

    print(f"Required dropdowns needing attention: {len(dropdowns)}")
    for name, ref, state in dropdowns:
        print(f"  - {name} [{ref}] -> {state}")
    return (
        [name for name, ref in empty_text],
        [f"{name} ({state})" for name, ref, state in dropdowns],
    )

def new_page_review():
    return {
        "stage": "opening the page",
        "verified": 0,
        "resume": "not checked",
        "remaining": None,
        "error": None,
        "verified_dropdowns": {},
        "choice_conflicts": []
    }

def prepare_application_page(
    page,
    url,
    report_path=None,
    application_facts=(),
    resume_path=None,
    *,
    review_mapping=review_profile_mapping,
    confirm_text=True,
    confirm_choices=True,
    review=None,
    use_saved_resume=False,
):
            if review is None:
                review = new_page_review()
            page.goto(url)

            page.get_by_role("textbox").first.wait_for(
                state="visible"
            )

            # Observe this browser page and keep its live registry.
            observation, target_registry = observe_page(page)
            resume_ref = find_resume_upload(observation["fields"])
            if use_saved_resume and resume_ref is not None and resume_path is None:
                saved_resume = Path(__file__).resolve().parent / "data/private/resume.pdf"
                if saved_resume.is_file():
                    resume_path = saved_resume
            review["resume"] = "no unique resume field identified" if resume_ref is None else "field found, no file supplied"
            if resume_ref is None:
                print("Resume upload: needs_input")
            else:
                target = resolve_target(observation, target_registry, resume_ref)
                if not target.evaluate(
                    "el => el instanceof HTMLInputElement && el.type === 'file'"
                ):
                    review["resume"] = "needs review: target is not a file input"
                    print("Resume upload skipped:", review["resume"])
                    resume_path = None

                field = next(
                    field for field in observation["fields"]
                    if field["control_ref"] == resume_ref
                )
                print("Resume upload target:", resume_ref)
                print("  Label:", field["label"])
                print("  Nearby text:", field["nearby_text"])

            if resume_path is not None:
                if resume_ref is None:
                    raise ValueError("Could not identify one resume upload field.")

                resume_file = resume_path.expanduser().resolve()
                if not resume_file.is_file():
                    raise FileNotFoundError(f"Resume file not found: {resume_file}")

                target = resolve_target(observation, target_registry, resume_ref)
                messages = page.get_by_role("status").or_(page.get_by_role("alert"))
                previous_messages = {
                    text.strip() for text in messages.all_inner_texts() if text.strip()
                }
                target.evaluate(r"""
                    (input, ref) => {
                        for (let box = input.parentElement; box; box = box.parentElement) {
                            if (box.matches("form, body")) break;
                            if (box.querySelectorAll('input[type="file"]').length !== 1) break;
                            if (/\b(?:resume|cv)\b/i.test(box.innerText)) {
                                box.setAttribute("data-applypilot-upload-scope", ref);
                                break;
                            }
                        }
                    }
                """, resume_ref)

                filenames = page.locator(
                    f'[data-applypilot-upload-scope="{resume_ref}"] .filename:visible'
                )
                names_before = [text.strip() for text in filenames.all_inner_texts()]
                selection = target.evaluate_handle("""
                    input => {
                        const record = { names: [] };
                        const capture = () => {
                            if (record.names.length === 0) {
                                record.names = Array.from(input.files, file => file.name);
                            }
                        };
                        input.addEventListener("input", capture, {capture: true, once: true});
                        input.addEventListener("change", capture, {capture: true, once: true});
                        return record;
                    }
                """)

                try:
                    target.set_input_files(str(resume_file))
                    names = selection.evaluate("record => record.names")
                finally:
                    selection.dispose()

                if names != [resume_file.name]:
                    raise ValueError(f"Resume selection unconfirmed. Recorded files: {names}")

                print(f"Browser selected resume file: {resume_file.name}")
                deadline = monotonic() + 5.0
                new_messages = []

                while True:
                    for text in messages.all_inner_texts():
                        text = text.strip()
                        if text and text not in previous_messages and text not in new_messages:
                            new_messages.append(text)
                            print("Page reported:", text)

                    outcome = resume_upload_outcome(resume_file.name, new_messages)
                    remaining = deadline - monotonic()
                    if outcome != "unconfirmed" or remaining <= 0:
                        break

                    sleep(min(0.2, remaining))
                    
                if outcome == "unconfirmed" and resume_file.name not in names_before:
                    names_after = [text.strip() for text in filenames.all_inner_texts()]
                    if resume_file.name in names_after:
                        outcome = f"{resume_file.name} shown on form"

                review["resume"] = outcome    

                print("Upload outcome:", outcome)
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

            review["stage"] = "mapping profile fields"

            # Ask the model to classify these observed controls.
            plan = map_profile_fields(candidates, review_mapping=review_mapping)

            candidate_refs = {candidate["control_ref"] for candidate in candidates}

            for field in observation["fields"]:
                if "linkedin" in (field["label"] or "").casefold():
                    ref = field["control_ref"]

                    for mapping in plan.mappings:
                        if mapping.control_ref == ref:
                            print("LinkedIn mapping:", mapping.profile_key)
                            print("Reason:", mapping.reason)

            profile_path = (
                Path(__file__).resolve().parent
                / "data/private/profile.json"
            )

            with open(profile_path, "r", encoding="utf-8") as file:
                profile = json.load(file)

            matched_count = 0

            review["stage"] = "filling profile fields"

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
                if mapping.profile_key == "phone":
                    existing = target.input_value().strip()
                    if existing:
                        separators = str.maketrans("", "", " ()-.\u00a0")
                        saved = value.translate(separators)
                        current = existing.translate(separators)

                        if current == saved:
                            print("phone: already present and verified")
                        elif re.fullmatch(r"\+1[0-9]{10}", saved) and current == saved[2:]:
                            print("phone: all 10 national digits already present")
                            review["choice_conflicts"].append(
                                "Phone — national digits match. Confirm the country selector shows +1."
                            )
                        else:
                            review["choice_conflicts"].append(
                                "Phone — the prefilled number differs from your saved number."
                            )
                        continue
                target.fill(value)

                actual = target.input_value()

                if mapping.profile_key == "phone" and actual != value:
                    separators = str.maketrans("", "", " ()-.\u00a0")
                    expected_phone = value.translate(separators)
                    actual_phone = actual.translate(separators)

                    if actual_phone != expected_phone:
                        truncated_by_mask = (
                            re.fullmatch(r"\+1[0-9]{10}", expected_phone)
                            and re.fullmatch(r"\([0-9]{3}\) [0-9]{3}-[0-9]{4}", actual)
                            and actual_phone == expected_phone[1:-1]
                        )
                        if not truncated_by_mask:
                            raise ValueError("Phone readback differs from the profile number.")

                        national_digits = expected_phone[2:]
                        target.fill(national_digits)
                        target.blur()

                        corrected = target.input_value().translate(separators)
                        if corrected != national_digits:
                            raise ValueError("Phone retry did not preserve all 10 national digits.")

                elif actual != value:
                    raise ValueError(
                        f"Filled value did not match for {mapping.profile_key}"
                    )

                print(f"{mapping.profile_key}: filled and verified")
                matched_count += 1
                review["verified"] += 1

            print("Resolved mappings:", matched_count)
            saved_facts = profile.get("facts", [])
            if not isinstance(saved_facts, list) or not all(
                isinstance(fact, str) for fact in saved_facts
            ):
                raise ValueError("Profile facts must be a list of strings.")
            
            facts = list(dict.fromkeys(
                fact.strip()
                for fact in [*saved_facts, *application_facts]
                if fact.strip()
            ))

            if facts:
                observation, target_registry = observe_page(page)
                review["stage"] = "preparing choices"
                review_and_apply_choices(
                    page, observation, target_registry, facts,
                    confirm_choices=confirm_choices, review=review,
                )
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
                review["verified"] += 1

            review["stage"] = "answering required text fields"
            report_empty_required_text_fields(
                page, facts, confirm_text=confirm_text, review=review,
            )
            review["stage"] = "checking remaining fields"
            review["remaining"] = report_remaining_required_fields(
                page, review["verified_dropdowns"]
            )


def preview_live_mapping(url, report_path=None, application_facts=(), resume_path=None):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        try:
            page = browser.new_page()
            prepare_application_page(page, url, report_path, application_facts, resume_path)
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("report_path", nargs="?")
    parser.add_argument("--fact", action="append", default=[])
    parser.add_argument("--resume", type=Path, help="Attach this resume to the identified field")
    args = parser.parse_args()
    

    preview_live_mapping(args.url, args.report_path, args.fact, resume_path=args.resume)
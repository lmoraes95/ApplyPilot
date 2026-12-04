import json
import sys
from pathlib import Path
from mapper import choose_option_number

from mapper import plan_choice_from_facts


def build_choice_plan(fields, facts):
    groups = {}
    plan = []

    for field in fields:
        if not field["visible"] or not field["enabled"]:
            continue

        if field["type"] == "radio":
            question = field.get("group_question")
            if question:
                key = ("radio", field["name"], question)
                groups.setdefault(key, []).append(
                    (field["label"], field["control_ref"])
                )

        elif field["type"] == "checkbox":
            question = field.get("group_question")
            fieldset_index = field.get("fieldset_index", -1)

            if question and fieldset_index >= 0:
                key = ("checkbox", fieldset_index, question)
                groups.setdefault(key, []).append(field)

        elif field["tag"] == "select" and field["label"]:
            key = ("select", field["control_ref"], field["label"])
            groups[key] = [
                (option["text"].strip(), field["control_ref"])
                for option in field["options"]
                if option["text"].strip() and option["value"] != ""
            ]

    for (kind, _, question), options in groups.items():
        if kind == "checkbox":
            choices = plan_checkbox_choices(question, options, facts)
            plan.append({
                "question": question,
                "kind": kind,
                "status": "proposed" if choices else "needs_input",
                "choices": choices,
            })
            continue
        labels = [label for label, ref in options]
        decision = plan_choice_from_facts(question, labels, facts)

        choices = []
        for number, sources in decision["choices"].items():
            label, control_ref = options[number - 1]
            choices.append({
                "label": label,
                "control_ref": control_ref,
                "sources": sources,
            })

        plan.append({
            "question": question,
            "kind": kind,
            "status": decision["status"],
            "choices": choices,
        })

    return plan


def review_choices(fields, facts):
    for item in build_choice_plan(fields, facts):
        print(f"{item['question']} -> {item['status']}")
        for choice in item["choices"]:
            print(f"  {item['kind']} {choice['label']} -> {choice['control_ref']}")
            print(f"  Supported by: {choice['sources']}")


def plan_checkbox_choices(question, options, facts):
    labels = [option["label"] for option in options]
    choices = {}

    for fact in facts:
        number = choose_option_number(question, labels, fact)
        if number is None:
            continue

        option = options[number - 1]
        control_ref = option["control_ref"]

        if control_ref not in choices:
            choices[control_ref] = {
                "label": option["label"],
                "control_ref": control_ref,
                "sources": [],
            }

        choices[control_ref]["sources"].append(fact)

    return list(choices.values())


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Usage: python choice_plan.py observation.json fact [fact ...]")

    observation = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    review_choices(observation["fields"], sys.argv[2:])
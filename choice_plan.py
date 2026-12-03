import json
import sys
from pathlib import Path

from mapper import plan_choice_from_facts


def review_choices(fields, facts):
    radio_groups = {}
    questions = []

    for field in fields:
        if not field["visible"] or not field["enabled"]:
            continue

        if field["type"] == "radio":
            question = field.get("group_question")
            if question:
                key = (field["name"], question)
                radio_groups.setdefault(key, []).append(field["label"])

        elif field["tag"] == "select" and field["label"]:
            labels = [
                option["text"].strip()
                for option in field["options"]
                if option["text"].strip() and option["value"] != ""
            ]
            questions.append((field["label"], labels))

    for (_, question), labels in radio_groups.items():
        questions.append((question, labels))

    for question, labels in questions:
        plan = plan_choice_from_facts(question, labels, facts)
        print(f"{question} -> {plan['status']}")
        for number, sources in plan["choices"].items():
            print(f"  {labels[number - 1]} <- {sources}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Usage: python choice_plan.py observation.json fact [fact ...]")

    observation = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    review_choices(observation["fields"], sys.argv[2:])
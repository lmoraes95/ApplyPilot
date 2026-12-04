from mapper import map_profile_fields


def review(candidate, key):
    print(candidate["label"])
    reply = input(f"Use your {key} for this field? [y/N]: ")
    return reply.strip().lower() == "y"


cases = [
    ("Where can we find your profile on LinkedIn?", "linkedin_url"),
    ("Where can we find your referrer's profile on LinkedIn?", "unmapped"),
]

for index, (question, expected) in enumerate(cases):
    candidate = {
        "control_ref": f"test_{index}",
        "label": question,
        "placeholder": None,
        "accessibility": f'- textbox "{question}"',
    }

    plan = map_profile_fields([candidate], review_mapping=review)
    actual = plan.mappings[0].profile_key
    print("Final mapping:", actual)
    assert actual == expected, f"Expected {expected}, got {actual}"
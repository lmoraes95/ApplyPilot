from mapper import map_profile_fields


# Each tuple contains:
# reference, observed label, expected profile key
cases = [
    ("case_01", "Given name", "first_name"),
    ("case_02", "Family name", "last_name"),
    ("case_03", "Your email address", "email"),
    ("case_04", "LinkedIn profile URL", "linkedin_url"),
    ("case_05", "Full legal name", None),
    ("case_06", "Reference person's email address", None),
    ("case_07", "Personal website", None),
    ("case_08", "", None),
    ("case_09", "Mobile Phone(Required)", "phone"),
    ("case_10", "Referring employee's phone number", None),
    ("case_11", "City*", "city"),
    ("case_12", "Zip / Postal*", "postal_code"),
    ("case_13", "ZIP Code", "postal_code"),
    ("case_14", "Which city would you prefer to work in?", None),
    ("case_15", "Referring employee's postal code", None),
]

candidates = []

for control_ref, label, expected_key in cases:
    candidates.append({
        "control_ref": control_ref,
        "label": label,
        "placeholder": "",
        "accessibility": ""
    })

# Case 13 tests the ZIP Code spelling on a separate form.
main_form = [c for c in candidates if c["control_ref"] != "case_13"]
alternate_form = [c for c in candidates if c["control_ref"] == "case_13"]

mappings = []
for form in (main_form, alternate_form):
    mappings.extend(map_profile_fields(form).mappings)

expected_by_ref = {}

for control_ref, label, expected_key in cases:
    expected_by_ref[control_ref] = expected_key

failures = 0

for mapping in mappings:
    expected_key = expected_by_ref[mapping.control_ref]

    if mapping.profile_key == "unmapped":
        actual_key = None
    else:
        actual_key = mapping.profile_key

    if actual_key == expected_key:
        print(f"PASS — {mapping.control_ref}")
    else:
        failures += 1
        print(
            f"FAIL — {mapping.control_ref}: "
            f"expected {expected_key!r}, "
            f"received {actual_key!r}"
        )
        print("Reason:", mapping.reason)

if failures:
    raise AssertionError(f"{failures} mapping checks failed.")

print(f"All {len(cases)} mapping checks passed.")
from playwright.sync_api import expect


def open_combobox_popup(page, combo):
    if combo.evaluate("el => el.matches('div[role=\"combobox\"][aria-haspopup=\"listbox\"]')"):
        if combo.get_attribute("aria-expanded") != "true":
            combo.click()
        expect(combo).to_have_attribute("aria-expanded", "true")

        popup_id = combo.get_attribute("aria-controls") or combo.get_attribute("aria-owns")
        if not popup_id:
            control_id = combo.get_attribute("id")
            if not control_id:
                raise ValueError("Expanded combobox has no identifiable listbox.")
            popup_id = f"{control_id}-list"

        popup = page.get_by_role("listbox").and_(page.locator(f'[id="{popup_id}"]'))
        expect(popup).to_have_count(1)
        expect(popup.get_by_role("option").first).to_be_visible()
        return combo, popup
    
    control = page.locator(".select__control").filter(has=combo)
    toggle = control.get_by_role("button", name="Toggle flyout", exact=True)
    expect(toggle).to_have_count(1)

    for attempt in (1, 2):
        if combo.get_attribute("aria-expanded") == "true":
            break

        toggle.click()

        try:
            expect(combo).to_have_attribute("aria-expanded", "true", timeout=5000)
            break
        except AssertionError:
            if attempt == 2:
                raise

    popup_id = combo.get_attribute("aria-controls")
    if not popup_id:
        raise ValueError("The expanded combobox has no popup reference.")

    popup = page.locator(f'[id="{popup_id}"]')
    expect(popup.get_by_role("option").first).to_be_visible()
    return control, popup



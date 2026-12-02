from playwright.sync_api import sync_playwright
from pathlib import Path
import json


test_profile = {
    "full_name": "Leon Moraes",
    "email": "moraes.data@gmail.com",
    "work_arrangement": "remote"
}


field_aliases = {
    "applicant_name": "full_name",
    "email_address": "email",
    "preferred_work_arrangement": "work_arrangement"
}


def build_fill_plan(field_inventory, profile, field_aliases):
    fill_plan = []
    for field_info in field_inventory:
        field_name = field_info["name"]
        answer = profile.get(field_name)
    
        if answer is None or answer == "":
            status = "needs_input"
    
    
        elif field_info["tag"] == "select":
            allowed_values = []
            for option in field_info["options"]:
                allowed_values.append(option["value"])
            if answer in allowed_values:
                status = "ready"
            else:
                status = "invalid_option"
    
    
        else:
            status = "ready"
    
        plan_item = {"field_name":field_name,
                        "answer":answer,
                        "status":status,
                        "id": field_info["id"],
                        "tag":field_info["tag"]}
        fill_plan.append(plan_item)

    return fill_plan


def observe_fields(page):
    fields = page.locator("input, textarea, select")
    field_inventory = []
    for field in fields.all():
        field_info = {
            "name": field.get_attribute("name"),
            "id": field.get_attribute("id"),
            "type": field.get_attribute("type"),
            "placeholder": field.get_attribute("placeholder"),
            "tag": field.evaluate("(element) => element.tagName.toLowerCase()"),
            #I'm not a huge javascript nerd, so I have to write down what this does.
            #element.labels retrieves labels connected tot he field, || [] creates an empty collection if nothing is there
            #array.from is simple enough and converts the collection into an array
            #.map extracts each label text and trims white space
            #.join combines the texts into one string
            "label": field.evaluate("""
            (element) => {
                const labels = Array.from(element.labels || []);
                return labels.map(label => label.textContent.trim()).join(" ");
                }
            """)
           }

            #we need to also label all fields from dropdown menus
        field_info["options"] = []
        if field_info["tag"] == "select":
            for option in field.locator("option").all():
                option_info = {
                    "value":option.get_attribute("value"),
                    "text":option.inner_text()

                }
                field_info["options"].append(option_info)

        field_inventory.append(field_info)

    return field_inventory


def execute_fill_plan(page, fill_plan):
    execution_results = []

    for item in fill_plan:
        if item["status"] != "ready":
            result = {
                "field_name": item["field_name"],
                "status": item["status"],
                "expected_value": item["answer"],
                "actual_value": None
            }
            execution_results.append(result)
            continue

        target = page.locator(f'#{item["id"]}')

        if item["tag"] == "select":
            target.select_option(value=item["answer"])
        else:
            target.fill(item["answer"])

        actual_value = target.input_value()

        if actual_value == item["answer"]:
            verification = "matched"
        else:
            verification = "mismatch"

        print(f"{item['field_name']}: {verification}")

        result = {
            "field_name": item["field_name"],
            "status": verification,
            "expected_value": item["answer"],
            "actual_value": actual_value
        }
        execution_results.append(result)

    return execution_results

def inspect_page(url,screenshot_path,observation_path,ready_role="textbox"):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(url)
        page.get_by_role(ready_role).first.wait_for(state="visible")

        field_inventory = observe_fields(page)
        print(field_inventory)

        observation = {
            "url": page.url,
            "title": page.title(),
            "page_text": page.locator("body").inner_text(),
            "accessibility": page.locator("body").aria_snapshot(),
            "fields": field_inventory
            }
        
        print(observation["accessibility"])
        
        Path(observation_path).parent.mkdir(parents=True, exist_ok=True)
        Path(screenshot_path).parent.mkdir(parents=True, exist_ok=True)

        with open(observation_path, "w", encoding="utf-8") as file:
            json.dump(observation, file, indent=2)  
        

        page.screenshot(path=screenshot_path)
        browser.close()




if __name__ == "__main__":
    job_id = "1d41e29d-d002-4f03-a5c0-78a94585eaed"

    base_url = f"https://ats.rippling.com/obie/jobs/{job_id}"

    job_url = f"{base_url}?jobSite=LinkedIn"

    application_url = (
        f"{base_url}/apply"
        f"?jobSite=LinkedIn&jobBoardSlug=obie"
        f"&jobId={job_id}&step=application"
    )

    inspect_page(
        job_url,
        "artifacts/obie_job.png",
        "artifacts/obie_job.json",
        ready_role="heading"
    )

    inspect_page(
        application_url,
        "artifacts/obie_page.png",
        "artifacts/obie_observation.json",
        ready_role="textbox"
    )
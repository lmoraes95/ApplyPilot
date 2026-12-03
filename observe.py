from playwright.sync_api import sync_playwright
from pathlib import Path
import json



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

def observe_page(page):
    field_inventory = observe_fields(page)

    observation = {
        "url": page.url,
        "title": page.title(),
        "page_text": page.locator("body").inner_text(),
        "accessibility": page.locator("body").aria_snapshot(),
        "fields": field_inventory
    }

    return observation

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

            observation = observe_page(page)

            print("Page:", observation["title"])
            print("Fields found:", len(observation["fields"]))

            Path(observation_path).parent.mkdir(
                parents=True,
                exist_ok=True
            )
            Path(screenshot_path).parent.mkdir(
                parents=True,
                exist_ok=True
            )

            with open(
                observation_path,
                "w",
                encoding="utf-8"
            ) as file:
                json.dump(
                    observation,
                    file,
                    indent=2,
                    ensure_ascii=False
                )

            page.screenshot(path=screenshot_path)

        finally:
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
import argparse

from playwright.sync_api import sync_playwright

from live_map import new_page_review, prepare_application_page
import json
from pathlib import Path
from mapper import plan_text_answer


def prepare_batch(urls, *, facts_by_url=None):
    if facts_by_url is None:
        facts_by_url = {}
    profile_file = Path(__file__).resolve().parent / "data/private/profile.json"
    profile = json.loads(profile_file.read_text(encoding="utf-8"))

    field_meanings = {
        "first_name": "first name",
        "last_name": "last name",
        "email": "email address",
        "phone": "phone number",
        "city": "current city of residence",
        "postal_code": "current residential postal code",
        "linkedin_url": "LinkedIn profile URL",
    }
    with sync_playwright() as playwright:
        browser_profile = Path(__file__).resolve().parent / "data/private/browser-profile"
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(browser_profile),
            headless=False,
        )
        try:
            review_items = []
            tab_reviews = []
            for number, url in enumerate(urls, start=1):
                review = new_page_review()
                tab_reviews.append((url, review))
                page = context.new_page()
                print(f"\n[{number}/{len(urls)}] {url}", flush=True)
                def defer_mapping(candidate, key):
                    label = (
                        candidate.get("label")
                        or candidate.get("placeholder")
                        or "Unnamed field"
                    )
                    value = profile.get(key)
                    meaning = field_meanings.get(key)
                    if meaning and isinstance(value, str) and value.strip():
                        value = value.strip()
                        fact = f"My {meaning} is {value}."
                        proposal = plan_text_answer(label, [fact])
                        if proposal and proposal["answer"] in (value, fact):
                            return True
                    review_items.append((number, label, key))
                    return False

                try:
                    prepare_application_page(
                        page,
                        url,
                        application_facts=facts_by_url.get(url, ()),
                        review_mapping=defer_mapping,
                        confirm_text=False,
                        confirm_choices=False,
                        review=review,
                        use_saved_resume=True,                        
                    )
                except Exception as error:
                    review["error"] = f"{type(error).__name__}: {error}"
                    print(f"Needs review: {type(error).__name__}: {error}")
            if review_items:
                print("\nProfile mappings to review")
                for tab, label, key in review_items:
                    print(f"  Tab {tab}: {label!r} — suggested profile field {key!r}")
            print("\nApplication tabs to review")
            for number, (url, review) in enumerate(tab_reviews, start=1):
                print(f"\nTab {number} | {url}")
                if review["error"]:
                    print(f"  Interrupted while {review['stage']}: {review['error']}")
                print(f"  Fields filled and verified: {review['verified']}")
                print(f"  Resume: {review['resume']}")
                for conflict in review["choice_conflicts"]:
                    print(f"  Review existing answer: {conflict}")
                if review["remaining"] is None:
                    print("  Final field check incomplete")
                    continue

                empty_text, dropdowns = review["remaining"]
                print(f"  Empty required text fields: {len(empty_text)}")
                for label in empty_text:
                    print(f"    - {label}")
                print(f"  Required dropdowns needing attention: {len(dropdowns)}")
                for label in dropdowns:
                    print(f"    - {label}")
            input("\nReview the open tabs. Press Enter here when you want to close them. ")
        finally:
            context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("urls", nargs="+", help="Application URLs to prepare in order")
    parser.add_argument(
        "--fact-for",
        nargs=2,
        action="append",
        default=[],
        metavar=("URL", "FACT"),
        help="Use this fact for this URL during the batch",
    )
    args = parser.parse_args()
    facts_by_url = {}
    for url, fact in args.fact_for:
        if url not in args.urls:
            parser.error(f"--fact-for URL is missing from the batch: {url}")
        facts_by_url.setdefault(url, []).append(fact)

    prepare_batch(args.urls, facts_by_url=facts_by_url)
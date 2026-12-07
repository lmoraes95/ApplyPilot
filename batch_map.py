import argparse

from playwright.sync_api import sync_playwright

from live_map import new_page_review, prepare_application_page


def prepare_batch(urls, *, facts_by_url=None):
    if facts_by_url is None:
        facts_by_url = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        try:
            context = browser.new_context()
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
            browser.close()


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
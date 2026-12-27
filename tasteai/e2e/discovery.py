"""Guest pantry, recommendation and playground tests for the isolated demo."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for width in (1440, 390):
            page = browser.new_page(viewport={"width": width, "height": 900})
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(os.getenv("DEMO_URL", "http://127.0.0.1:8000"))
            page.wait_for_selector("[data-compare]")
            page.click("#kitchen summary")
            page.fill("#pantry", "rice, coconut, ginger")
            page.fill("#search-input", "vegetarian under 250")
            with page.expect_response("**/food/search") as first:
                page.click("#pantry-form button")
            result = first.value.json()["recommendations"]
            assert result and all(r["vegetarian"] and r["price_inr"] <= 250 and r["pantry"]["available"] for r in result)
            expect(page.locator("#best-result .coverage")).to_be_visible()
            with page.expect_response("**/food/search") as second:
                page.click("#best-result .related")
            similar = second.value.json()["recommendations"]
            assert similar and all(r["dish_id"] != result[0]["dish_id"] and r["vegetarian"]
                                   and r["price_inr"] <= 250 and r["similarity"] for r in similar)
            page.click('[data-view="reference"]')
            expect(page.locator("#reference-list")).to_contain_text("Dosa")
            page.fill("#reference-query", "chicken biryani")
            page.press("#reference-query", "Enter")
            expect(page.locator("#reference-list")).to_contain_text("103 kcal")
            page.click('[data-view="lab"]')
            expect(page.locator("#lab-cards article")).to_have_count(5, timeout=20000)
            assert page.evaluate("document.documentElement.scrollWidth") == width
            if os.getenv("CAPTURE_DIR"):
                page.evaluate("window.scrollTo(0,0)")
                page.screenshot(path=str(Path(os.environ["CAPTURE_DIR"]) / f"lab-{width}.jpg"), quality=80)
            page.fill("#lab-query", "peanut allergy")
            page.click("#lab-form button")
            expect(page.locator("#lab-status")).to_contain_text("No candidates")
            assert not errors, errors
            page.close()
            print("Discovery passed", width)
        browser.close()


if __name__ == "__main__":
    run()

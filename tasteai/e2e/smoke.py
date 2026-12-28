"""Run against an isolated demo server, with Playwright and Chromium installed."""
import os

from playwright.sync_api import expect, sync_playwright


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for width in (1440, 390):
            page = browser.new_page(viewport={"width": width, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(os.getenv("DEMO_URL", "http://127.0.0.1:8000"))
            page.wait_for_selector("[data-compare]")
            assert page.evaluate("document.documentElement.scrollWidth") == width
            for i in (0, 1):
                page.locator("[data-compare]").nth(i).check()
            page.click("#compare-open")
            expect(page.locator("#comparison tr")).to_have_count(13)
            expect(page.locator("#comparison th[scope=row]")).to_have_text([
                "Dish", "Kitchen", "Cuisine", "Meal", "Budget", "In pantry", "Price", "Price source",
                "Diet", "Spice / 10", "Crunch / 10", "Portion / 10", "Ingredients",
            ])
            expect(page.locator("#comparison tr").filter(has_text="Price source").locator("td")).to_have_text(
                ["Fictional menu", "Fictional menu"])
            page.keyboard.press("Escape")
            page.click("#compare-clear")
            page.fill("#search-input", "spicy chicken biryani under ₹300")
            page.press("#search-input", "Enter")
            expect(page.locator("#best-result")).to_contain_text("₹320")
            page.fill("#search-input", "vegetarian dinner under ₹250")
            page.press("#search-input", "Enter")
            page.wait_for_selector("[data-compare]")
            for followup in ("less spicy", "no paneer"):
                page.fill("#refinement", followup)
                with page.expect_response("**/food/search") as response:
                    page.press("#refinement", "Enter")
                results = response.value.json()["recommendations"]
                assert results and all(row["price_inr"] < 250 and row["vegetarian"] for row in results)
                assert all(row["attributes"]["dataset_metadata"]["meal_type"] == "main_course" for row in results)
            assert all("paneer" not in str(row["ingredients"]).lower() for row in results)
            page.click("#why-best")
            expect(page.locator("#refine-note")).to_contain_text(results[0]["name"])
            page.click("#assistant-panel summary")
            page.click("#ask-assistant")
            expect(page.locator("#assistant-answer")).to_contain_text("could not be verified")
            page.fill("#search-input", "vegetarian dinner under ₹1,000")
            page.press("#search-input", "Enter")
            expect(page.locator("#limits")).to_contain_text("Under ₹1000")
            page.fill("#refinement", "same budget but non veg")
            with page.expect_response("**/food/search") as switched:
                page.press("#refinement", "Enter")
            updated = switched.value.json()
            assert updated["intent"]["budget_max"] == 1000
            assert updated["recommendations"] and all(not r["vegetarian"] for r in updated["recommendations"])
            expect(page.locator("#limits")).to_contain_text("Non-vegetarian")
            page.fill("#search-input", "I love Chicken 65. Give me something vegetarian without paneer, but keep the crispiness and spicy flavor.")
            with page.expect_response("**/food/search") as initial:
                page.press("#search-input", "Enter")
            parsed = initial.value.json()
            assert parsed["intent"]["reference_dish"] == "chicken 65"
            assert parsed["intent"]["attribute_targets"] == {"crunch": "high", "spice": "high"}
            assert parsed["recommendations"]
            expect(page.locator("#limits")).to_contain_text("Reference · chicken 65")
            page.fill("#refinement", "within ₹200, no egg")
            with page.expect_response("**/food/search") as refined:
                page.press("#refinement", "Enter")
            dishes = refined.value.json()["recommendations"]
            assert dishes and all(d["vegetarian"] and d["price_inr"] <= 200
                                  and "paneer" not in str(d["ingredients"]).lower() for d in dishes)
            expect(page.locator("#limits")).to_contain_text("Up to ₹200")
            print("Reference and budget refinement passed", width)
            assert not errors, errors
            print("passed", width)
            page.close()
        browser.close()


if __name__ == "__main__":
    run()

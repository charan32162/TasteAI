"""Creates a disposable account on an isolated local test server."""
import os
import secrets
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


def run():
    url = os.getenv("DEMO_URL", "http://127.0.0.1:8000")
    if urlparse(url).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use an isolated local database for registration tests")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.click("#setup-open")
        page.click("#setup-skip")
        expect(page.locator("#setup-panel")).to_be_hidden()
        page.click("#setup-open")
        page.click("#setup-register")
        page.fill("#auth-name", "Demo User")
        page.fill("#auth-email", secrets.token_hex(10) + "@example.test")
        page.fill("#auth-password", secrets.token_urlsafe(18) + "1!Aa")
        with page.expect_response("**/food/search") as initial:
            page.click("#auth-submit")
        assert initial.value.ok
        page.click("#setup-chips button:first-child")
        page.select_option("#setup-diet", "vegetarian")
        page.fill("#setup-avoid", "garlic")
        page.fill("#setup-budget", "240")
        page.press("#setup-spice", "Home")
        assert page.locator("#setup-panel").evaluate("el => el.scrollWidth <= el.clientWidth")
        with page.expect_response("**/food/search") as result:
            page.click("#setup-save")
        rows = result.value.json()["recommendations"]
        assert rows and all(r["vegetarian"] and r["price_inr"] <= 240 for r in rows)
        assert all("garlic" not in str(r["ingredients"]).lower() for r in rows)
        page.set_viewport_size({"width": 1440, "height": 900})
        page.click("#setup-open")
        expect(page.locator("#setup-cuisines")).to_have_value("Andhra")
        expect(page.locator("#setup-spice")).to_have_value("0")
        page.click("#setup-insights summary")
        expect(page.locator("#setup-counts")).to_contain_text("Tried")
        page.check("#setup-allergy")
        with page.expect_response("**/food/search") as blocked:
            page.click("#setup-save")
        assert not blocked.value.json()["recommendations"]
        page.click("#setup-open")
        expect(page.locator("#setup-allergy")).to_be_checked()
        page.click("#setup-signout")
        expect(page.locator("#setup-open")).to_have_text("Quick setup")
        assert not errors, errors
        browser.close()
        print("Passed guest skip, onboarding, profile persistence, allergy abstention and sign-out")


if __name__ == "__main__":
    run()

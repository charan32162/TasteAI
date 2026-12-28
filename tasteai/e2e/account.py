"""Exercise the lifecycle of a newly created random local test account."""
import os
import secrets
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


def run():
    url = os.getenv("DEMO_URL", "http://127.0.0.1:8000")
    if urlparse(url).hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("Provide an isolated local demo server")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(timezone_id="Asia/Kolkata")
        page.set_default_timeout(8000)
        browser_zone = page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone")
        assert browser_zone in {"Asia/Kolkata", "Asia/Calcutta"}
        email = secrets.token_hex(12) + "@example.test"
        password = secrets.token_urlsafe(24)
        updated = secrets.token_urlsafe(24)
        page.goto(url)

        def authenticate(secret, signup=False):
            page.click("#auth-action")
            if signup:
                page.click("#auth-switch")
                page.fill("#auth-name", "Test account")
            page.fill("#auth-email", email)
            page.fill("#auth-password", secret)
            page.click("#auth-submit")
            expect(page.locator("#setup-open")).to_have_text("My account")

        authenticate(password, signup=True)
        with page.expect_response("**/food/feedback") as response:
            page.click("#best-result [data-action=save]")
        assert response.value.ok
        page.click("[data-view=saved]")
        page.click("[data-unsave]")
        expect(page.locator("#saved-list")).to_contain_text("Nothing saved")
        page.click("[data-view=taste]")
        expect(page.locator("#value-spice")).to_have_text("Unknown")
        with page.expect_response("**/users/me/taste-profile") as update:
            page.uncheck("#learning-enabled")
        assert update.value.json()["learning_enabled"] is False
        def remember(phrase, expected):
            page.fill("#memory-input", phrase)
            with page.expect_response(lambda r: r.url.endswith("/food-memory") and r.request.method == "POST") as stored:
                page.click("#memory-form button")
            response = stored.value
            assert response.request.post_data_json["time_zone"] == browser_zone
            assert response.status == 201, (browser_zone, response.status)
            assert response.json()["permanence"] == expected

        remember("Never recommend paneer", "explicit")
        expect(page.locator("#memories-list")).to_contain_text("paneer")
        page.click("[data-delete-memory]")
        expect(page.locator("#memories-list")).to_contain_text("No food memories")
        remember("Avoid paneer", "explicit")
        expect(page.locator("#memories-list")).to_contain_text("explicit")
        remember("Avoid paneer today", "temporary")
        expect(page.locator("#memories-list")).to_contain_text("explicit")
        expect(page.locator("#memories-list")).to_contain_text("temporary")
        page.locator(".memory-row").filter(has_text="temporary").locator("[data-delete-memory]").click()
        expect(page.locator(".memory-row")).to_have_count(1)
        expect(page.locator("#memories-list")).to_contain_text("explicit")
        print("Permanent and temporary memory scopes passed", browser_zone)
        with page.expect_response("**/users/me/taste-profile") as resumed:
            page.check("#learning-enabled")
        assert resumed.value.json()["learning_enabled"] is True
        page.click("#setup-open")
        page.select_option("#setup-diet", "vegetarian")
        with page.expect_response("**/food/search") as search:
            page.click("#setup-save")
        matches = search.value.json()["recommendations"]
        assert matches and all(dish["vegetarian"] for dish in matches)
        page.once("dialog", lambda dialog: dialog.accept("5"))
        with page.expect_response("**/food/feedback") as rated:
            page.click("#best-result [data-action=tried]")
        event = rated.value.json()["event_id"]
        page.click("[data-view=history]")
        expect(page.locator("#history-list")).to_contain_text("rated 5/5")
        page.once("dialog", lambda dialog: dialog.accept("2"))
        with page.expect_response(f"**/food/history/{event}") as corrected:
            page.click(f"[data-edit-rating='{event}']")
        assert corrected.value.json()["rating"] == 2
        expect(page.locator("#history-list")).to_contain_text("rated 2/5")
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_response(f"**/food/history/{event}") as removed:
            page.click(f"[data-forget-event='{event}']")
        assert removed.value.status == 204
        expect(page.locator("[data-edit-rating]")).to_have_count(0)
        print("Vegetarian setup, rating correction and feedback removal passed")
        page.click("#setup-open")
        page.click("#account-security > summary")
        page.fill("#password-old", password)
        page.fill("#password-new", updated)
        page.click("#change-password button")
        expect(page.locator("#setup-open")).to_have_text("Quick setup")
        authenticate(updated)
        page.click("#setup-open")
        page.click("#account-security > summary")
        page.click("#end-sessions")
        expect(page.locator("#setup-open")).to_have_text("Quick setup")
        authenticate(updated)
        page.click("#setup-open")
        page.click("#account-security > summary")
        page.click("#close-account summary")
        page.fill("#close-password", updated)
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_response("**/users/me/close") as closed:
            page.click("#confirm-close button")
        assert closed.value.status == 204
        expect(page.locator("#setup-open")).to_have_text("Quick setup")
        browser.close()
        print("Test account lifecycle passed")


if __name__ == "__main__":
    run()

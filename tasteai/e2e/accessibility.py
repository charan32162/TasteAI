"""Audit an isolated running TasteAI demo with a local axe-core installation."""
import os
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


def main():
    url = os.getenv("DEMO_URL", "http://127.0.0.1:8000")
    if urlparse(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Use an isolated local demo")
    axe = Path(os.getenv("AXE_PATH", "node_modules/axe-core/axe.min.js")).read_text(encoding="utf8")
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for theme, width in [("light", 1366), ("dark", 390)]:
            page = browser.new_page(color_scheme=theme, viewport={"width": width, "height": 900},
                                    reduced_motion="reduce")
            page.set_default_timeout(8000)
            page.goto(url)
            page.wait_for_selector("#best-result .dish-card")
            page.evaluate(axe)

            def check(view):
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), view
                if page.locator("dialog[open]").count():
                    assert page.evaluate("document.activeElement.closest('dialog[open]') !== null"), view
                report = page.evaluate("""async () => {
                    const {violations, incomplete, passes} = await axe.run(document);
                    return {violations, incomplete: incomplete.map(rule => rule.id), passes: passes.length};
                }""")
                print(theme, view, report["passes"], "passed rules,", report["incomplete"],
                      "incomplete,", len(report["violations"]), "violations", flush=True)
                for violation in report["violations"]:
                    failures.append(violation["id"])
                    seen = set()
                    for node in violation["nodes"]:
                        message = node["failureSummary"]
                        if message not in seen:
                            print(violation["id"], node["target"], message, flush=True)
                            seen.add(message)

            check("discover")
            page.locator("[data-compare]").nth(0).check()
            page.locator("[data-compare]").nth(1).check()
            page.click("#compare-open")
            check("comparison")
            page.keyboard.press("Escape")
            page.click("#compare-clear")
            page.click("#kitchen summary")
            check("pantry")
            page.click("#setup-open")
            check("setup")
            page.keyboard.press("Escape")
            page.click("#auth-action")
            check("sign-in")
            page.keyboard.press("Escape")
            page.click("[data-view=lab]")
            page.click("#lab-form button")
            page.wait_for_selector("#lab-cards article")
            check("lab")
            page.click("[data-view=reference]")
            page.wait_for_selector("#reference-list article")
            check("reference")
            page.close()
        browser.close()
    if failures:
        raise AssertionError(f"axe violations: {sorted(set(failures))}")


if __name__ == "__main__":
    main()

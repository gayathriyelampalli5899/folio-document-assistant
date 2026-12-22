"""Run via python -m tests.browser with Playwright and a local Chrome installation."""

import os
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from folio.main import create_app


def check_browser(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(6500)
    page.goto("http://127.0.0.1:8899")
    expect(page.locator("#selected")).to_have_text("3 sources")
    page.evaluate("document.fonts.ready")
    page.screenshot(path="test-results/home.png")
    page.locator(".card").nth(1).click()
    expect(page.locator(".reply")).to_contain_text("April 30")
    page.locator("#question").fill("How many participants are planned?")
    page.locator("#send").click()
    expect(page.locator(".reply").last).to_contain_text("240")
    page.screenshot(path="test-results/chat.png")
    page.locator(".cite").first.click()
    expect(page.locator(".passage.mark")).to_contain_text("April 30")
    page.screenshot(path="test-results/evidence.png")
    page.keyboard.press("Escape")
    page.locator("#compare").click()
    expect(page.locator(".comparison .claim")).to_have_count(3)
    page.screenshot(path="test-results/compare.png")
    page.locator(".comparison .cite").last.click()
    expect(page.locator(".passage.mark")).to_contain_text("ethics approval")
    page.keyboard.press("Escape")
    page.locator("#new").click()
    page.locator("#input").set_input_files(
        {
            "name": "Release.txt",
            "mimeType": "text/plain",
            "buffer": b"The Orion release is planned for July 15.",
        }
    )
    expect(page.locator("#selected")).to_have_text("1 source")
    page.locator("#question").fill("When is the Orion release?")
    page.locator("#question").press("Enter")
    expect(page.locator(".reply")).to_contain_text("July 15")
    page.reload()
    page.locator("#history .row").first.locator("button").first.click()
    expect(page.locator(".reply")).to_contain_text("July 15")
    page.locator(".cite").first.click()
    page.locator(".danger").click()
    page.locator(".danger").click()
    expect(page.locator("#count")).to_have_text("3")
    expect(page.locator("#history .row")).to_have_count(1)
    page.locator("#picker").click()
    page.locator("input[type=checkbox]").first.check()
    page.locator(".action").click()
    expect(page.locator("#selected")).to_have_text("1 source")
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    expect(page.locator(".card")).to_have_count(3)
    page.evaluate("document.fonts.ready")
    page.screenshot(path="test-results/mobile.png")
    page.locator(".card").last.click()
    expect(page.locator(".reply")).to_contain_text("ethics approval")
    page.locator(".cite").first.click()
    expect(page.locator(".passage.mark")).to_contain_text("ethics approval")
    page.keyboard.press("Escape")
    page.locator("#menu").click()
    page.locator("#new").click()
    expect(page.locator("h1")).to_be_visible()
    assert not errors, errors


def run(test):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        config = uvicorn.Config(
            create_app(Path(tmp) / "browser.db", model=""), port=8899, access_log=False
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(80):
                if server.started:
                    break
                time.sleep(0.1)
            assert server.started
            browser = playwright.chromium.launch(
                channel=os.getenv("BROWSER_CHANNEL", "chrome") or None
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            test(page)
            browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    run(check_browser)
    print("Browser workflow passed.")

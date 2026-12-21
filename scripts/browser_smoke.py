"""Optional end-to-end browser smoke: pip install playwright; playwright install chromium.
For system Chromium, set CHROMIUM_PATH. Run against an isolated seeded demo server.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    options = {"executable_path":os.environ["CHROMIUM_PATH"]} if os.getenv("CHROMIUM_PATH") else {}
    browser = p.chromium.launch(**options, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width":1440,"height":1000})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(os.getenv("SMOKE_URL","http://127.0.0.1:8000"))
    page.get_by_role("heading",name="Evaluation overview").wait_for()
    page.get_by_text("Support candidate",exact=True).first.wait_for()
    if os.getenv("SCREENSHOT_PATH"): page.screenshot(path=os.environ["SCREENSHOT_PATH"],full_page=True)
    page.get_by_role("button",name="New evaluation").click()
    page.locator("input[name=name]").fill("Browser smoke")
    page.get_by_role("button",name="Start evaluation").click()
    page.get_by_role("heading",name="Browser smoke").wait_for()
    page.get_by_role("button",name="Inspect 12 traces").click()
    page.get_by_role("heading",name="Trace explorer").wait_for()
    page.locator("[data-action=trace]").first.click()
    page.get_by_role("heading",name="Trace ",exact=False).last.wait_for()
    page.get_by_role("button",name="Close dialog").click()
    page.get_by_role("button",name="Compare runs").click()
    page.get_by_role("button",name="Compare",exact=True).click()
    page.get_by_text("Regression gate passed",exact=True).wait_for()
    page.get_by_role("button",name="Datasets").click()
    page.get_by_role("button",name="Import JSON").click()
    page.locator("textarea[name=json]").fill('{"name":"Browser test dataset","cases":[{"id":"q","question":"1+1?","reference":"2"}]}')
    page.get_by_role("button",name="Import",exact=True).click()
    page.get_by_role("heading",name="Browser test dataset").wait_for()
    page.set_viewport_size({"width":390,"height":844})
    page.get_by_role("button",name="Overview").click()
    page.get_by_role("heading",name="Evaluation overview").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile page overflows"
    assert not errors, errors
    browser.close()
print("Browser smoke passed: desktop overview, run creation, trace details, comparison, import, mobile overflow.")

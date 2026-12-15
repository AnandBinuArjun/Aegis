"""Playwright headless Chromium E2E, security (XSS), and accessibility checks for AEGIS Command."""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

COMMAND_HTML = Path(__file__).resolve().parents[2] / "apps" / "command-dashboard" / "index.html"


def test_command_dashboard_ui_accessibility_and_xss():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(COMMAND_HTML.as_uri())

            # Title and safety disclosure banner
            assert "AEGIS Command" in page.title()
            banner = page.locator('[role="alert"]')
            assert banner.is_visible()
            assert "SANDBOX SIMULATION ONLY" in banner.inner_text()

            # Light / Dark theme toggle
            assert page.locator("html").get_attribute("data-theme") == "dark"
            page.click("#themeBtn")
            assert page.locator("html").get_attribute("data-theme") == "light"
            page.click("#themeBtn")
            assert page.locator("html").get_attribute("data-theme") == "dark"

            # Quick-fill synthetic account buttons
            page.click("#fillSupBtn")
            assert page.input_value("#email") == "claire.supervisor@synthetic.example.org"
            page.click("#fillOpBtn")
            assert page.input_value("#email") == "sam.operator@synthetic.example.org"

            # Verify XSS escaping helper neutralises dangerous markup
            payload = "<img src=x onerror=\"window.__xss=1\">"
            escaped = page.evaluate("(v) => esc(v)", payload)
            assert escaped == "&lt;img src=x onerror=&quot;window.__xss=1&quot;&gt;"
            assert page.evaluate("() => window.__xss") is None

            # Verify accessible button labels and form labels exist
            assert page.locator('label[for="email"]').is_visible()
            assert page.locator('label[for="password"]').is_visible()
            assert page.locator('#themeBtn').get_attribute("aria-label")
        finally:
            browser.close()

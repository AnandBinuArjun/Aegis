"""Playwright headless Chromium E2E, security (XSS), and live operator workflow tests."""

from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]
COMMAND_HTML = REPO_ROOT / "apps" / "command-dashboard" / "index.html"
APPS_DIR = REPO_ROOT / "apps"
DEMO_PASSWORD = "AegisSandbox!Password2026"


def test_command_dashboard_ui_accessibility_and_xss():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(COMMAND_HTML.as_uri())

            assert "AEGIS Command" in page.title()
            banner = page.locator('[role="alert"]')
            assert banner.is_visible()
            assert "SANDBOX SIMULATION ONLY" in banner.inner_text()

            assert page.locator("html").get_attribute("data-theme") == "dark"
            page.click("#themeBtn")
            assert page.locator("html").get_attribute("data-theme") == "light"
            page.click("#themeBtn")
            assert page.locator("html").get_attribute("data-theme") == "dark"

            page.click("#fillSupBtn")
            assert page.input_value("#email") == "claire.supervisor@synthetic.example.org"
            page.click("#fillOpBtn")
            assert page.input_value("#email") == "sam.operator@synthetic.example.org"

            payload = '<img src=x onerror="window.__xss=1">'
            escaped = page.evaluate("(v) => esc(v)", payload)
            assert escaped == "&lt;img src=x onerror=&quot;window.__xss=1&quot;&gt;"
            assert page.evaluate("() => window.__xss") is None

            assert page.locator('label[for="email"]').is_visible()
            assert page.locator('label[for="password"]').is_visible()
            assert page.locator("#themeBtn").get_attribute("aria-label")
        finally:
            browser.close()


def _wait_for_http(url: str, timeout_s: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = httpx.get(url, timeout=1.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Server did not become ready at {url}")


def test_command_dashboard_live_login_sos_and_ack():
    """Full live browser E2E: FastAPI + static dashboard + login + SOS + ACK."""
    import os

    backend_env = {**os.environ, "CORS_ALLOWED_ORIGINS": "http://127.0.0.1:3011"}
    backend_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--app-dir",
            str(REPO_ROOT / "backend"),
            "--host",
            "127.0.0.1",
            "--port",
            "8011",
        ],
        env=backend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    web_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "http.server",
            "3011",
            "--bind",
            "127.0.0.1",
            "--directory",
            str(APPS_DIR),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_http("http://127.0.0.1:8011/health")
        _wait_for_http("http://127.0.0.1:3011/command-dashboard/index.html")

        # Create synthetic SOS via API as Alice
        login_res = httpx.post(
            "http://127.0.0.1:8011/api/v1/auth/login",
            json={"email": "alice.member@synthetic.example.org", "password": DEMO_PASSWORD},
            timeout=5.0,
        )
        assert login_res.status_code == 200
        alice_token = login_res.json()["access_token"]
        sos_res = httpx.post(
            "http://127.0.0.1:8011/api/v1/events",
            headers={
                "Authorization": f"Bearer {alice_token}",
                "Idempotency-Key": f"pw-e2e-{int(time.time())}",
            },
            json={
                "event_type": "SOS_ACTIVATED",
                "occurred_at": datetime.now(timezone.utc).isoformat(),
            },
            timeout=5.0,
        )
        assert sos_res.status_code == 202

        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page()
                page.goto("http://127.0.0.1:3011/command-dashboard/index.html")
                page.fill("#apiBase", "http://127.0.0.1:8011")
                page.click("#fillOpBtn")
                page.click("#loginBtn")

                page.wait_for_selector("#workspaceView:not([hidden])", timeout=10000)
                page.wait_for_selector(".inc-card", timeout=10000)
                page.locator(".inc-card").first.click()

                page.wait_for_selector("#detailContent:not([hidden])", timeout=10000)
                assert "EVENT_PERSISTED" in page.locator("#detMeta").inner_text()

                page.click("#ackBtn")
                page.wait_for_selector("#actionToast.ok", timeout=10000)
                assert "RESPONDER_ACKNOWLEDGED" in page.locator("#detMeta").inner_text()
            finally:
                browser.close()
    finally:
        backend_proc.terminate()
        web_proc.terminate()
        backend_proc.wait(timeout=5)
        web_proc.wait(timeout=5)

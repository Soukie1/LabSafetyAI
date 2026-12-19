"""Capture reproducible UI screenshots from the locally running full-stack app.

Prerequisites:
  1. The FastAPI backend is serving the built frontend at http://127.0.0.1:8000.
  2. The demo database has been seeded with ``backend/scripts/seed_demo.py``.
  3. Playwright (Python) and Microsoft Edge are available.
"""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "docs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000"


def main() -> None:
    report: dict = {"screenshots": [], "console_errors": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True, args=["--disable-gpu"])
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1, locale="zh-CN")
        page = context.new_page()
        page.on("console", lambda msg: report["console_errors"].append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda exc: report["console_errors"].append(str(exc)))

        def shot(name: str) -> None:
            path = FIG / name
            page.screenshot(path=str(path), full_page=False)
            report["screenshots"].append({"file": name, "bytes": path.stat().st_size})

        # 1. Welcome / new question view.
        page.goto(f"{BASE}/chat", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1500)
        shot("fig_ui_home.png")

        # 2. Ask a real question through the UI and capture the grounded answer.
        page.locator(".composer-input textarea").fill("浓硫酸和氢氧化钠能放在一起吗？")
        page.locator(".send-button").click()
        page.wait_for_selector(".assistant-column .answer-card", timeout=30000)
        page.wait_for_timeout(1800)
        shot("fig_ui_qa.png")
        report["qa_answer_preview"] = page.locator(".assistant-column .answer-text").last.inner_text()[:320]

        # 3. Knowledge graph explorer (default focus: concentrated sulfuric acid).
        page.goto(f"{BASE}/graph", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(2600)
        shot("fig_ui_graph.png")
        # Exercise the derivation toggle and verify the closure view works.
        page.locator(".derived-switch").click()
        page.wait_for_timeout(2200)
        shot("fig_ui_graph_closure.png")
        page.locator(".derived-switch").click()
        page.wait_for_timeout(1000)

        # 4. Knowledge base list and the original-text drawer.
        page.goto(f"{BASE}/documents", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1700)
        shot("fig_ui_documents.png")
        page.locator(".doc-card").first.click()
        page.wait_for_selector(".drawer-content", timeout=15000)
        page.wait_for_timeout(700)
        shot("fig_ui_document_detail.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)

        # 5. Dashboard with seeded demonstration data (clearly labelled in UI as demo).
        page.goto(f"{BASE}/dashboard", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(2200)
        shot("fig_ui_dashboard.png")
        report["dashboard_text_preview"] = page.locator("body").inner_text()[:550]

        # 6. Narrow viewport smoke check (not included as a paper figure by default).
        page.set_viewport_size({"width": 430, "height": 900})
        page.goto(f"{BASE}/chat", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1200)
        shot("fig_ui_mobile_check.png")

        browser.close()
    (FIG / "ui_capture_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

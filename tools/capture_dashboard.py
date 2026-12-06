"""Capture real browser screenshots of the Streamlit dashboard (Playwright + Chromium).

Starts `streamlit run app.py` headless, drives it in a real browser, runs an
inspection on the sample dataset and saves screenshots to docs/screenshots/.
Usage:  python tools/capture_dashboard.py
"""
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
PORT = 8521
URL = f"http://localhost:{PORT}"


def wait_up(url, timeout=90):
    for _ in range(timeout * 2):
        try:
            urllib.request.urlopen(url, timeout=2)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py",
         "--server.port", str(PORT), "--server.headless", "true",
         "--browser.gatherUsageStats", "false"],
        cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        if not wait_up(URL):
            print("server did not start"); return 1
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            br = p.chromium.launch()
            pg = br.new_page(viewport={"width": 1500, "height": 1600})
            pg.goto(URL, wait_until="networkidle", timeout=60000)
            pg.wait_for_timeout(3000)
            SHOTS.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(SHOTS / "13_dashboard_initial.jpg"), full_page=True)
            # click Run Inspection
            btn = pg.get_by_role("button", name="Run Inspection")
            btn.click()
            # wait for the result banner / tabs to render
            pg.wait_for_selector("text=Overall result", timeout=120000)
            pg.wait_for_timeout(4000)
            pg.screenshot(path=str(SHOTS / "14_dashboard_results.jpg"), full_page=True)
            # open the Evidence tab for a component-level view
            try:
                pg.get_by_role("tab", name="Evidence").click()
                pg.wait_for_timeout(2500)
                pg.screenshot(path=str(SHOTS / "15_dashboard_evidence_tab.jpg"), full_page=True)
            except Exception as e:
                print("evidence tab screenshot skipped:", str(e)[:80])
            br.close()
        print("dashboard screenshots saved to docs/screenshots/")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())

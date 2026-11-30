"""Probe the deployed app: does the selector fix and the capacity fix serve? Exit 0 only when 'Start retirement of A001' appears after choosing A001."""
import re, sys
from playwright.sync_api import sync_playwright
base = sys.argv[1].rstrip("/") + "/~/+"
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1500, "height": 1100})
    pg.goto(base + "/journey-1", timeout=120000)
    pg.wait_for_selector("[data-testid='stMain']", timeout=120000); pg.wait_for_timeout(6000)
    t = pg.inner_text("[data-testid='stMain']")
    if "sandboxes are busy" in t:
        print("BUSY"); sys.exit(2)
    pg.get_by_role("combobox", name=re.compile("Agent in focus")).first.click(timeout=60000)
    pg.get_by_role("option", name=re.compile(r"^A001\b")).first.click(); pg.wait_for_timeout(7000)
    ok = pg.get_by_role("button", name="Start retirement of A001 →").count() == 1
    print("SELECTOR_FIX_LIVE" if ok else "OLD_BUILD"); sys.exit(0 if ok else 1)

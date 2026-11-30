"""Browser sweep of every cockpit page: load, wait for render, record visible errors, footer presence and a screenshot.
Usage: python scripts/ui_sweep.py <ui_url> <out_dir>   (needs Playwright + Chromium). Exit 1 if any page shows an exception."""
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

PAGES = ["home", "journey-1", "journey-2", "journey-3", "journey-4", "journey-5", "build", "operate", "live-run", "architecture", "reference"]
ERR = re.compile(r"(Traceback|AttributeError|KeyError|TypeError|NameError|ModuleNotFoundError|ValueError|StreamlitAPIException|Control plane unreachable)[^\n]*")
base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
res = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1500, "height": 1000})
    for name in PAGES:
        pg.goto(f"{base}/{name}")
        pg.wait_for_selector("[data-testid='stMain']", timeout=60000)
        pg.wait_for_timeout(6000)
        txt = pg.inner_text("[data-testid='stMain']")
        m = ERR.search(txt)
        res[name] = {"chars": len(txt), "error": m.group(0) if m else None, "footer": "Demo and learning" in txt}
        pg.screenshot(path=str(out / f"{name}.png"), full_page=True)
    b.close()
print(json.dumps(res, indent=1))
sys.exit(1 if any(v["error"] for v in res.values()) else 0)

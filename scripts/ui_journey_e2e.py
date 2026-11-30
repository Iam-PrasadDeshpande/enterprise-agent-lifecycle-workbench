"""Drive the full retirement journey through the REAL UI in a browser (guided mode): stage 1 -> 5 for the focus agent of a scenario preset.
Usage: python scripts/ui_journey_e2e.py <ui_url> <out_dir> [preset-label-prefix]   e.g.  "D"  (Hybrid SAP + AWS). Exit 1 on any failed expectation."""
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
preset = sys.argv[3] if len(sys.argv) > 3 else "D"
log, fails = [], []


def ok(name, cond):
    log.append((name, bool(cond)))
    if not cond:
        fails.append(name)


def settle(pg, ms=2500):
    pg.wait_for_timeout(ms)
    pg.wait_for_function("() => !document.querySelector('[data-testid=stStatusWidget]')", timeout=90000)
    pg.wait_for_timeout(500)


def click(pg, name, exact=False, timeout=60000):
    b = pg.get_by_role("button", name=name, exact=exact).first
    b.wait_for(timeout=timeout)
    b.click()
    settle(pg)


def main_text(pg):
    return pg.inner_text("[data-testid='stMain']")


with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1500, "height": 1100})
    pg.goto(f"{base}/journey-1")
    pg.wait_for_selector("[data-testid='stMain']", timeout=60000)
    settle(pg, 5000)
    # choose scenario preset in sidebar
    if preset != "D":                       # D is the default preset
        pg.get_by_role("combobox", name=re.compile("Scenario")).first.click()
        pg.get_by_role("option", name=re.compile(rf"^{preset} ·")).click()
        settle(pg, 4000)
    t = main_text(pg)
    ok("stage 1 shows footprint", "Dedicated" in t and "Shared" in t)
    pg.screenshot(path=str(out / "e2e_1_understand.png"), full_page=True)
    click(pg, re.compile(r"Start retirement of"))
    settle(pg, 3000)
    ok("moved to stage 2", "Plan and approve" in main_text(pg))
    click(pg, "Generate / refresh plan")
    t = main_text(pg)
    # clear A2A / consumer blockers if present
    for _ in range(6):
        acks = pg.get_by_role("button", name=re.compile(r"^Acknowledge ")).all()
        if not acks:
            break
        acks[0].click()
        settle(pg)
        click(pg, "Generate / refresh plan")
    t = main_text(pg)
    ok("plan has no blockers", "No blocking conditions" in t)
    pg.screenshot(path=str(out / "e2e_2_plan.png"), full_page=True)
    click(pg, "Dry run (0 mutations)")
    ok("dry run reports zero mutations", "0 mutations" in main_text(pg))
    for _ in range(4):
        ap = pg.get_by_role("button", name=re.compile(r"^Approve as ")).all()
        ap = [a for a in ap if a.is_enabled()]
        if not ap:
            break
        ap[0].click()
        settle(pg)
    ok("plan approved", "Plan APPROVED" in main_text(pg))
    click(pg, re.compile(r"Continue to stage 3"))
    settle(pg, 3000)
    click(pg, "Auto-play to verification (demo)", timeout=90000)
    settle(pg, 4000)
    t = main_text(pg)
    ok("stage 3 reached verification", "Execution reached verification" in t)
    pg.screenshot(path=str(out / "e2e_3_execute.png"), full_page=True)
    click(pg, re.compile(r"Continue to stage 4"))
    settle(pg, 4000)
    t = main_text(pg)
    ok("stage 4 all paths denied", "All denied as expected" in t and "yes" in t)
    ok("stage 4 no regressions", "identical to baseline" in t)
    pg.screenshot(path=str(out / "e2e_4_verify.png"), full_page=True)
    click(pg, re.compile(r"Continue to stage 5"))
    settle(pg, 4000)
    click(pg, "Close retirement as independent validator")
    settle(pg, 3000)
    t = main_text(pg)
    ok("closure accepted", "Closure ACCEPTED" in t)
    ok("what-changed table shown", "What changed" in t)
    expect_agent = {"A": "A004", "B": "A006", "C": "A009", "D": "A012", "E": "A014", "F": "A008", "G": "A001"}[preset]
    ok(f"retired the expected agent {expect_agent}", f"COMP-ART-{expect_agent}" in t and f"COMP-MEM-{expect_agent}" in t or f"COMP-GRANT-{expect_agent}" in t)
    pg.screenshot(path=str(out / "e2e_5_close.png"), full_page=True)
    br.close()
print(json.dumps({"preset": preset, "checks": log, "failures": fails}, indent=1))
sys.exit(1 if fails else 0)

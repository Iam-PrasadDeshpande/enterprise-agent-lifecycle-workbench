"""Phone-width (390px, iPhone UA) scan of every page and tab: horizontal page overflow, elements wider than the viewport, Streamlit exceptions. Usage: mobile_scan.py <base-url>. (Vega chart internals show as false positives.)"""
import sys, asyncio
from playwright.async_api import async_playwright
BASE = sys.argv[1]
PAGES = ["", "journey-1", "journey-2", "journey-3", "journey-4", "journey-5", "build", "operate", "architecture", "live-run", "reference"]
JS = """() => { const iw=innerWidth; const off=[]; for (const e of document.querySelectorAll('[data-testid="stMain"] *')) { const r=e.getBoundingClientRect(); if (r.width>0 && r.right>iw+2 && !e.closest('[data-testid="stGraphVizChart"],[data-testid="stDataFrame"],[data-baseweb="tab-list"],[data-testid="stTabs"] [role="tablist"],table,pre,code,[data-testid="stCodeBlock"],[data-testid="stJson"],.stMarkdown table')) off.push(e.tagName+'.'+(e.className||'').toString().slice(0,40)); }
  return {docOver: document.documentElement.scrollWidth-iw, off: off.slice(0,5), exc: document.querySelectorAll('[data-testid="stException"]').length}; }"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148", is_mobile=True, has_touch=True)
        for pg in PAGES:
            page = await ctx.new_page()
            await page.goto(f"{BASE}/{pg}", wait_until="domcontentloaded")
            try:
                await page.wait_for_selector('[data-testid="stMain"] h1, [data-testid="stMain"] .ttl, [data-testid="stMain"] h3', timeout=25000)
            except Exception:
                pass
            await page.wait_for_timeout(4000)
            tabs = await page.query_selector_all('[role="tab"]')
            names = [(await t.inner_text()).strip() for t in tabs]
            res = [("page", await page.evaluate(JS))]
            for i, t in enumerate(tabs):
                try:
                    await t.evaluate('e=>e.click()'); await page.wait_for_timeout(1500)
                    res.append((names[i], await page.evaluate(JS)))
                except Exception as e:
                    res.append((names[i], {"click_error": str(e)[:60]}))
            bad = [(n, r) for n, r in res if r.get("docOver", 0) > 2 or r.get("off") or r.get("exc") or r.get("click_error")]
            print(f"/{pg or 'home'}: {len(res)} views, {'OK' if not bad else 'ISSUES'}")
            for n, r in bad: print("   ", n, r)
            await page.close()
        await b.close()
asyncio.run(main())

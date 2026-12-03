"""Measured UX audit of the cockpit (desktop 1440x900 and phone 390x844): accessibility names, heading structure, touch targets, small text, colour contrast of the design tokens,
horizontal overflow, load time, tab density, disabled-without-explanation buttons, diagrams without a text alternative.
Usage: python scripts/ux_audit.py <base_url> <out.json>"""
import json, re, sys, time
from playwright.sync_api import sync_playwright

BASE, OUT = sys.argv[1].rstrip("/"), sys.argv[2]
PAGES = ["", "journey-1", "journey-2", "journey-3", "journey-4", "journey-5", "build", "operate", "live-run", "architecture", "reference"]

JS = """() => {
  const main = document.querySelector('[data-testid="stMain"]'); const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const inter = [...main.querySelectorAll('button, a, input, textarea, [role="tab"], [role="combobox"], [role="checkbox"], [role="slider"]')].filter(vis);
  const name = e => (e.getAttribute('aria-label') || e.innerText || e.getAttribute('title') || e.getAttribute('placeholder') || '').trim();
  const noname = inter.filter(e => !name(e) && !(e.labels && e.labels.length)).length;
  const small = inter.filter(e => { const r = e.getBoundingClientRect(); return r.height < 44 || r.width < 44; }).length;
  const fs = {}; for (const e of main.querySelectorAll('p,span,li,td,th,label,div,button,a')) { if (!e.childNodes.length) continue; const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 2); if (!own || !vis(e)) continue;
     const s = parseFloat(getComputedStyle(e).fontSize); if (s < 12) { const k = (e.className && e.className.toString().slice(0, 30)) || e.tagName; fs[k] = (fs[k] || 0) + 1; } }
  const heads = [...main.querySelectorAll('h1,h2,h3,h4')].map(h => h.tagName);
  const disabled = [...main.querySelectorAll('button[disabled]')].filter(vis).map(b => ({ text: (b.innerText || '').slice(0, 40), hasHelp: !!(b.closest('[data-testid="stTooltipHoverTarget"]') || b.getAttribute('title')) }));
  const graphs = [...main.querySelectorAll('[data-testid="stGraphVizChart"]')].filter(vis).length;
  const graphAlt = [...main.querySelectorAll('[data-testid="stExpander"]')].some(x => /text description|as text/i.test(x.innerText));
  return { noname, interactive: inter.length, smallTargets: small, smallFonts: fs, h1: heads.filter(h => h === 'H1').length, headings: heads.slice(0, 12), disabled, graphs, graphAlt,
           docOver: document.documentElement.scrollWidth - innerWidth, scrollH: main.scrollHeight, tabs: [...main.querySelectorAll('[role="tab"]')].filter(vis).map(t => t.innerText.trim()) };
}"""


def lum(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


TOKENS = {"muted text on white (#5b6b7b)": ("#5b6b7b", "#ffffff"), "badge b-syn": ("#ffffff", "#7a4fb5"), "badge b-loc/b-ok": ("#ffffff", "#2e7d32"), "badge b-sim": ("#ffffff", "#1565c0"),
          "badge b-demo/b-warn": ("#ffffff", "#9a5b00"), "badge b-none": ("#ffffff", "#6b7785"), "badge b-bad": ("#ffffff", "#b3261e"), "banner text": ("#6b4a00", "#fff8e6"),
          "pill": ("#0b4a82", "#e3f0fb"), "pill rev": ("#1b5e20", "#e8f5e9"), "step done": ("#1b5e20", "#e8f5e9"), "link/brand on white": ("#1f4e79", "#ffffff"),
          "caption overlay (video)": ("#e8eef5", "#0f2034")}


def run(p, label, vp, ua=None):
    br = p.chromium.launch()
    ctx = br.new_context(viewport=vp, **({"user_agent": ua, "is_mobile": True, "has_touch": True} if ua else {}))
    res = []
    for pg_name in PAGES:
        pg = ctx.new_page(); t0 = time.time()
        pg.goto(f"{BASE}/{pg_name}", wait_until="domcontentloaded")
        try:
            pg.wait_for_function("() => (document.querySelector('[data-testid=stMain]')||{innerText:''}).innerText.length > 300", timeout=60000)
        except Exception:
            pass
        load = round(time.time() - t0, 1); pg.wait_for_timeout(4000)
        r = pg.evaluate(JS); r.update(page="/" + (pg_name or "home"), load_s=load); res.append(r)
        pg.close()
    br.close()
    return res


if __name__ == "__main__":
    with sync_playwright() as p:
        out = {"viewport_desktop": run(p, "desktop", {"width": 1440, "height": 900}),
               "viewport_phone": run(p, "phone", {"width": 390, "height": 844}, "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"),
               "contrast": {k: {"ratio": ratio(*v), "passes_AA_normal_text": ratio(*v) >= 4.5} for k, v in TOKENS.items()}}
    json.dump(out, open(OUT, "w"), indent=1)
    for k, r in out["contrast"].items():
        print(("OK   " if r["passes_AA_normal_text"] else "FAIL ") + f"{k}: {r['ratio']}")
    for v in ("viewport_desktop", "viewport_phone"):
        print("==", v)
        for r in out[v]:
            print(f"{r['page']:14} load {r['load_s']}s h1={r['h1']} noname={r['noname']} smallTargets={r['smallTargets']}/{r['interactive']} overflow={r['docOver']} graphs={r['graphs']} alt={r['graphAlt']} "
                  f"disabledNoHelp={sum(1 for d in r['disabled'] if not d['hasHelp'])} tabs={len(r['tabs'])} smallFonts={sum(r['smallFonts'].values())}")

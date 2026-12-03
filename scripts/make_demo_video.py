"""Build the ALDW demo video: records the LIVE app in one browser session while an offline text-to-speech voice (Windows SAPI) narrates.
Usage: python scripts/make_demo_video.py [base_url] [out_dir]   (default: the public Streamlit app, artifacts/demo_video)
Steps: 1) synthesize narration per scene  2) drive the app, scene by scene, with on-screen key-detail captions  3) mux video + audio + subtitles with ffmpeg (imageio-ffmpeg).
Nothing here writes to the app's repository or deploys anything; the app's per-visitor sandbox is the only state touched."""
import json, os, re, subprocess, sys, time, traceback, wave
from pathlib import Path
from playwright.sync_api import sync_playwright
import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_script import SCENES

BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://enterprise-agent-lifecycle-workbench.streamlit.app").rstrip("/")
APP = BASE + "/~/+/" if "streamlit.app" in BASE and "/~/+" not in BASE else BASE
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "artifacts/demo_video"); OUT.mkdir(parents=True, exist_ok=True)
MOBILE = bool(os.environ.get("DEMO_MOBILE"))
W, H = (390, 844) if MOBILE else (1440, 810)
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
VOICE, RATE = "Microsoft Zira Desktop", -1
FF = imageio_ffmpeg.get_ffmpeg_exe()
FAIL = []


# ------------------------------------------------------------------ narration
def synth(sc):
    wav = OUT / f"{sc['id']}.wav"; txt = OUT / f"{sc['id']}.txt"
    txt.write_text(sc["say"], encoding="utf8")
    ps = (f"Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SelectVoice('{VOICE}'); $s.Rate={RATE}; "
          f"$s.SetOutputToWaveFile('{wav}'); $s.Speak([IO.File]::ReadAllText('{txt}', [Text.Encoding]::UTF8)); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    with wave.open(str(wav)) as w:
        sc["dur"] = w.getnframes() / w.getframerate()
    sc["wav"] = wav


# ------------------------------------------------------------------ browser helpers (same selectors as scripts/ui_full_regression.py)
def settle(pg, ms=1800):
    pg.wait_for_timeout(ms)
    try:
        pg.wait_for_function("() => !document.querySelector('[data-testid=stStatusWidget]')", timeout=120000)
    except Exception:
        pass
    pg.wait_for_timeout(300)


def main(pg): return pg.inner_text("[data-testid='stMain']")
def w(pg, s): pg.wait_for_timeout(int(s * 1000))


def safe(name, fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        FAIL.append(f"{name}: {repr(e)[:160]}")
        print("  ! step failed:", name, repr(e)[:120], flush=True)


def scroll_main(pg, y):
    pg.evaluate("(y)=>{const m=document.querySelector('[data-testid=stMain]'); m.scrollTo({top:y,behavior:'smooth'})}", y)


def scroll_text(pg, text, block="start"):
    pg.evaluate("""([t,b])=>{const m=document.querySelector('[data-testid=stMain]'); const els=[...m.querySelectorAll('h1,h2,h3,h4,p,strong,span,label,button,[role=tab]')];
        const e=els.find(x=>x.innerText&&x.innerText.includes(t)); if(e){e.scrollIntoView({behavior:'smooth',block:b})}}""", [text, block])


def flash(pg, loc):
    loc.evaluate("e=>{e.scrollIntoView({block:'center',behavior:'smooth'}); e.style.transition='box-shadow .3s'; e.style.boxShadow='0 0 0 4px #f5a623'; setTimeout(()=>{e.style.boxShadow=''},2600)}")
    w(pg, 0.9)


def btn(pg, name, exact=False, timeout=60000, wait=True, show=True):
    b = pg.get_by_role("button", name=name, exact=exact).first
    b.wait_for(timeout=min(timeout, 45000))
    if show:
        flash(pg, b)
    b.click()
    if wait:
        settle(pg)


def tab(pg, name, wait=1.5):
    t = pg.get_by_role("tab", name=re.compile(name)).first
    flash(pg, t); t.click(); settle(pg, int(wait * 1000))


def pick_scenario(pg):
    """The sidebar list is long and virtualised: filter by typing instead of scrolling."""
    pg.get_by_role("combobox", name=re.compile("Scenario")).first.click(timeout=60000)
    pg.keyboard.type("Cross-platform"); w(pg, 1)
    pg.get_by_role("option", name=re.compile("Cross-platform")).first.click(timeout=30000); settle(pg, 3000)


def pick(pg, label, option_regex):
    pg.get_by_role("combobox", name=re.compile(label)).first.click(timeout=90000)
    pg.get_by_role("option", name=re.compile(option_regex)).first.click(timeout=60000)
    settle(pg, 2500)


TITLE = {"home": "My Home", "journey-1": "1 Understand footprint", "journey-2": "2 Plan & approve", "journey-3": "3 Execute", "journey-4": "4 Verify & reconcile",
         "journey-5": "5 Close & follow up", "build": "Agent lifecycle", "operate": "Run, simulate, assure", "live-run": "Live run", "architecture": "Complete architecture", "reference": "Research & standards"}


def nav(pg, name, wait=3500):
    pg.get_by_role("link", name=TITLE[name]).first.click()
    settle(pg, wait)


def approve_all(pg):
    for _ in range(16):
        if "Plan APPROVED" in main(pg):
            return
        ap = [x for x in pg.get_by_role("button", name=re.compile(r"Approve as ")).all() if x.is_enabled()]
        if ap:
            flash(pg, ap[0]); ap[0].click(); settle(pg, 4000)
        else:
            w(pg, 3)


def gen_plan(pg):
    if re.search(r"RET-\w+ (AWAITING_APPROVAL|APPROVED|EXECUTING)", main(pg)):
        return
    for _ in range(3):
        btn(pg, "Generate / refresh plan")
        try:
            pg.wait_for_function("() => !document.body.innerText.includes('Generate the plan to continue')", timeout=45000)
            break
        except Exception:
            pass
    w(pg, 0.8)


CAP_JS = """([step,title,bullets])=>{let d=document.getElementById('aldw-cap'); if(!d){d=document.createElement('div'); d.id='aldw-cap'; document.body.appendChild(d);}
 d.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:2147483000;background:rgba(15,32,52,.94);color:#fff;padding:9px 26px 11px;font-family:Segoe UI,Arial,sans-serif;pointer-events:none;border-top:3px solid #f5a623';
 d.innerHTML='<div style="font-size:11px;letter-spacing:.14em;color:#9fb6d0;font-weight:700">'+step+' &nbsp;·&nbsp; ALDW DEMO &nbsp;·&nbsp; SYNTHETIC DATA &nbsp;·&nbsp; SIMULATED CALENDAR</div>'
  +'<div style="font-size:21px;font-weight:800;margin:2px 0 4px">'+title+'</div><div style="font-size:14.5px;line-height:1.45;color:#e8eef5">'+bullets.map(b=>'• '+b).join('<br>')+'</div>';}"""


def caption(pg, sc):
    if MOBILE:
        return
    pg.evaluate(CAP_JS, [sc["step"], sc["title"], sc["bullets"]])


CARD = """<html><body style="margin:0;background:linear-gradient(135deg,#0f2034,#1f4e79);color:#fff;font-family:Segoe UI,Arial,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh">
<div style="max-width:1000px;padding:40px"><div style="letter-spacing:.2em;font-size:14px;color:#9fb6d0;font-weight:700">ENTERPRISE AGENT LIFECYCLE &amp; DECOMMISSIONING WORKBENCH</div>
<h1 style="font-size:46px;line-height:1.15;margin:14px 0 22px">%s</h1><ul style="font-size:23px;line-height:1.7;color:#dbe7f3">%s</ul>
<div style="margin-top:26px;font-size:15px;color:#9fb6d0">Synthetic data · simulated calendar · no live SAP, Microsoft, AWS or vendor connection · https://enterprise-agent-lifecycle-workbench.streamlit.app/</div></div></body></html>"""


def card(pg, sc):
    pg.set_content(CARD % (sc["title"], "".join(f"<li>{b}</li>" for b in sc["bullets"])))


# ------------------------------------------------------------------ scene actions (each paced to roughly fill the narration)
def pre_home(pg):
    pg.goto(APP, timeout=120000); pg.wait_for_selector("[data-testid='stMain']", timeout=120000); settle(pg, 7000)


def a_home(pg):
    w(pg, 5); scroll_main(pg, 300); w(pg, 4)
    safe("advisor chip", lambda: btn(pg, re.compile(r"Retire A012 and show what shared")))
    w(pg, 3); scroll_text(pg, "Plan", "start"); w(pg, 5); scroll_main(pg, 900); w(pg, 5)


def a_arch(pg):
    nav(pg, "architecture", 6000); w(pg, 2)
    scroll_main(pg, 420); w(pg, 8)
    safe("suite tab", lambda: tab(pg, "Agent suite architecture", 3)); scroll_main(pg, 380); w(pg, 10)
    safe("flow tab", lambda: tab(pg, "Data & credential flow", 2)); w(pg, 4)


def a_build(pg):
    nav(pg, "build", 4000)
    safe("open agent", lambda: pick(pg, "Open agent", r"A010"))
    scroll_main(pg, 500); w(pg, 3)
    safe("gates tab", lambda: tab(pg, "Gates & transitions", 2.5)); scroll_text(pg, "Signal gate", "center"); w(pg, 7)
    safe("ops tab", lambda: tab(pg, "Operations & economics", 4)); w(pg, 2)
    scroll_text(pg, "Active signals", "start"); w(pg, 7); scroll_main(pg, 1500); w(pg, 6)


def a_econ(pg):
    nav(pg, "operate", 4000)
    safe("portfolio tab", lambda: tab(pg, "Portfolio economics", 4)); w(pg, 3)
    scroll_text(pg, "Agents with telemetry", "start"); w(pg, 6)
    scroll_text(pg, "Chargeback by business owner", "start"); w(pg, 9)
    scroll_text(pg, "Active lifecycle signals", "start"); w(pg, 6)


def a_owner(pg):
    safe("scenario H", lambda: pick_scenario(pg))
    safe("identity tab", lambda: tab(pg, "Identity & permissions", 3)); w(pg, 3)
    safe("owner leaves", lambda: btn(pg, "Owner leaves")); w(pg, 4)
    safe("new owner", lambda: pick(pg, "New owner", r"Deputy"))
    safe("reassign", lambda: btn(pg, "Reassign ownership")); w(pg, 4)
    safe("recertify", lambda: btn(pg, re.compile("Recertify access"))); w(pg, 4)
    scroll_text(pg, "Permission view", "start"); w(pg, 5)
    safe("drift", lambda: btn(pg, "Simulate undeclared access")); w(pg, 5)


def a_j1(pg):
    nav(pg, "journey-1", 4500)
    safe("start", lambda: btn(pg, re.compile(r"Start retirement of A012"))); w(pg, 3)
    scroll_text(pg, "Landscape" if False else "HYBRID", "start"); scroll_main(pg, 700); w(pg, 7)
    for t in ("Dedicated", "Shared", "Dependants"):
        safe("tab " + t, lambda t=t: tab(pg, t, 2)); w(pg, 4)


def a_j2(pg):
    nav(pg, "journey-2", 4000)
    safe("plan", lambda: gen_plan(pg)); w(pg, 3)
    scroll_text(pg, "Consumer notice", "start"); w(pg, 8)
    safe("notice", lambda: btn(pg, re.compile("Issue consumer notice"))); w(pg, 4)
    safe("dry run", lambda: btn(pg, "Dry run (0 mutations)")); w(pg, 3)
    scroll_text(pg, "Approvals", "start"); w(pg, 2)
    safe("approvals", lambda: approve_all(pg)); w(pg, 4)


def a_j3(pg):
    safe("to stage 3", lambda: btn(pg, re.compile(r"Continue to stage 3"))); w(pg, 4)
    safe("run early", lambda: btn(pg, "Auto-play to verification (demo)", timeout=120000)); w(pg, 7)
    def advance():
        pg.get_by_label("Advance days").fill("14"); pg.get_by_label("Advance days").press("Enter"); settle(pg, 1800)
        btn(pg, "Advance simulated clock")
    safe("advance clock", advance); w(pg, 4)
    safe("auto-play", lambda: btn(pg, "Auto-play to verification (demo)", timeout=120000)); settle(pg, 4000)
    safe("wait verify", lambda: pg.wait_for_function("() => document.body.innerText.includes('Execution reached verification')", timeout=90000))
    scroll_text(pg, "Execution reached verification", "start"); w(pg, 6); scroll_main(pg, 600); w(pg, 5)


def a_j4(pg):
    safe("to stage 4", lambda: btn(pg, re.compile(r"Continue to stage 4"))); settle(pg, 4000)
    scroll_text(pg, "Paths probed", "start"); w(pg, 6)
    scroll_text(pg, "Entitlement access attempts", "start"); w(pg, 7)
    scroll_text(pg, "Dedicated-component cleanup", "start"); w(pg, 8)


def a_block(pg):
    nav(pg, "journey-5", 4500)
    safe("close refused", lambda: btn(pg, "Close retirement as independent validator")); settle(pg, 3000); w(pg, 6)
    nav(pg, "operate", 4000); safe("identity tab", lambda: tab(pg, "Identity & permissions", 3))
    scroll_text(pg, "closure is blocked", "start"); w(pg, 6)
    safe("require", lambda: btn(pg, re.compile("Require joint IT"))); w(pg, 3)
    safe("business", lambda: btn(pg, "Business sign-off")); w(pg, 3)
    safe("it", lambda: btn(pg, "IT sign-off")); w(pg, 4)
    safe("revoke", lambda: btn(pg, re.compile(r"Revoke ENT-A012-SHADOW"))); w(pg, 5)


def a_close(pg):
    nav(pg, "journey-5", 4500)
    safe("close", lambda: btn(pg, "Close retirement as independent validator")); settle(pg, 4000)
    scroll_text(pg, "Closure ACCEPTED", "start"); w(pg, 7)
    scroll_text(pg, "Retirement report", "start"); w(pg, 8)
    def lesson():
        t = pg.get_by_label("Add a lesson learned"); flash(pg, t)
        t.fill("Tell the period-close team earlier: their dashboard depended on this agent."); t.press("Enter"); settle(pg, 1500)
        btn(pg, re.compile("Add lesson"))
    safe("lesson", lesson); w(pg, 5)
    safe("export", lambda: btn(pg, "Export tamper-evident evidence")); w(pg, 5)


def a_sims(pg):
    nav(pg, "operate", 4000); safe("sims tab", lambda: tab(pg, "Hands-on simulations", 3)); w(pg, 4)
    def run():
        pg.get_by_text("Identity & access", exact=True).first.click(); settle(pg, 1500)
        btn(pg, "Run simulation", timeout=90000); settle(pg, 5000)
        pg.wait_for_function("() => document.body.innerText.includes('cross_platform_identity_lifecycle: ')", timeout=90000)
    safe("run sim", run); w(pg, 4)
    scroll_text(pg, "Before / after permission views", "start"); w(pg, 10)


def a_evid(pg):
    nav(pg, "operate", 4000); safe("evidence tab", lambda: tab(pg, "Evidence & assurance", 3)); w(pg, 5)
    safe("findings", lambda: tab(pg, "Findings & limits", 3)); w(pg, 3); scroll_text(pg, "Source missing", "start"); w(pg, 8)


def a_ref(pg):
    nav(pg, "reference", 4000); safe("industry tab", lambda: tab(pg, "Industry practices", 3)); w(pg, 4)
    scroll_text(pg, "Core lifecycle", "start"); w(pg, 12); scroll_main(pg, 700); w(pg, 8)


ACTIONS = {"home": a_home, "arch": a_arch, "build": a_build, "econ": a_econ, "owner": a_owner, "j1": a_j1, "j2": a_j2, "j3": a_j3, "j4": a_j4, "block": a_block, "close": a_close,
           "sims": a_sims, "evid": a_evid, "ref": a_ref}
SC = {s["id"]: s for s in SCENES}
PRE = {"home": None}
import os
if os.environ.get("DEMO_CHAPTER"):                       # additional chapters: scripts/demo_chapter<N>.py provides SCENES + build_actions(helpers)
    import importlib
    _m = importlib.import_module(f"demo_chapter{os.environ['DEMO_CHAPTER']}")
    SCENES = _m.SCENES; SC = {s["id"]: s for s in SCENES}
    ACTIONS, PRE = _m.build_actions(globals())


# ------------------------------------------------------------------ main
def record():
    marks = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        extra = dict(user_agent=UA, is_mobile=True, has_touch=True) if MOBILE else {}
        ctx = br.new_context(viewport={"width": W, "height": H}, record_video_dir=str(OUT / "raw"), record_video_size={"width": W, "height": H}, **extra)
        pg = ctx.new_page(); t0 = time.time()
        pg.set_default_timeout(30000)
        for sc in SCENES:
            print(f"== {sc['id']} ({sc['dur']:.0f}s narration)", flush=True)
            if sc["id"] in ("intro", "outro") or sc.get("card"):
                card(pg, sc); start = time.time(); marks.append((sc, start - t0)); w(pg, sc["dur"] + 1.2)
                continue
            fn = ACTIONS[sc["id"]]
            try:
                if sc["id"] == "home":
                    pre_home(pg)
                elif PRE.get(sc["id"]):
                    PRE[sc["id"]](pg)
                caption(pg, sc)
                start = time.time(); marks.append((sc, start - t0))
                fn(pg)
                caption(pg, sc)                                    # keep the caption after navigation
            except Exception as e:
                FAIL.append(f"{sc['id']}: {repr(e)[:200]}"); print("  ! scene failed", traceback.format_exc()[-300:], flush=True)
                start = marks[-1][1] + t0 if marks and marks[-1][0] is sc else time.time()
            rest = sc["dur"] + 1.0 - (time.time() - start)
            if rest > 0:
                w(pg, rest)
        total = time.time() - t0
        vpath = pg.video.path()
        ctx.close(); br.close()
    return Path(vpath), marks, total


def srt_time(t):
    ms = int(t * 1000); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_outputs(video, marks):
    # subtitles: split narration into sentences, timed proportionally inside each scene's narration window
    lines, idx = [], 1
    for sc, off in marks:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", sc["say"]) if s.strip()]
        tot = sum(len(s) for s in sents); t = off
        for s in sents:
            d = sc["dur"] * len(s) / tot
            lines.append(f"{idx}\n{srt_time(t)} --> {srt_time(t + d)}\n{s}\n"); idx += 1; t += d
    (OUT / "ALDW_demo.srt").write_text("\n".join(lines), encoding="utf8")
    (OUT / "ALDW_demo_transcript.md").write_text("# ALDW demo transcript\n\n" + "\n\n".join(f"## {sc['step']} - {sc['title']}\n\n" + "\n".join(f"- {b}" for b in sc["bullets"]) + f"\n\n> {sc['say']}" for sc, _ in marks), encoding="utf8")
    cmd = [FF, "-y", "-i", str(video)]
    for sc, _ in marks:
        cmd += ["-i", str(sc["wav"])]
    cmd += ["-i", str(OUT / "ALDW_demo.srt")]
    fl = "".join(f"[{i + 1}:a]adelay={int(off * 1000)}:all=1[a{i}];" for i, (sc, off) in enumerate(marks)) + "".join(f"[a{i}]" for i in range(len(marks))) + f"amix=inputs={len(marks)}:normalize=0:dropout_transition=0[aout]"
    cmd += ["-filter_complex", fl, "-map", "0:v", "-map", "[aout]", "-map", f"{len(marks) + 1}:s", "-c:v", "libx264", "-preset", "medium", "-crf", "26", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
            "-c:s", "mov_text", "-metadata:s:s:0", "language=eng", "-movflags", "+faststart", str(OUT / "ALDW_demo.mp4")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-1500:]); raise SystemExit("ffmpeg failed")


if __name__ == "__main__":
    for sc in SCENES:
        synth(sc)
    print(f"narration total {sum(s['dur'] for s in SCENES) / 60:.1f} min", flush=True)
    video, marks, total = record()
    build_outputs(video, marks)
    (OUT / "run_report.json").write_text(json.dumps({"scenes": [{"id": s["id"], "start": round(o, 1), "narration_s": round(s["dur"], 1)} for s, o in marks], "recorded_s": round(total, 1), "failed_steps": FAIL}, indent=1))
    print("DONE", OUT / "ALDW_demo.mp4", "failed steps:", len(FAIL))
    for f in FAIL:
        print("  -", f)

"""Shared UI building blocks: branding/CSS, header, banner, footer, stage template, guided-mode API wrapper."""
import os
import sys
from pathlib import Path
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client as C
from content import BRAND, JOURNEY, PRESETS, ROLE_PERSONA

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

CSS = """<style>
:root{--ink:#1b2733;--muted:#5b6b7b;--line:#d5dde8;--brand:#1f4e79;--soft:#f3f6fa}
.block-container{padding-top:4.2rem;max-width:1500px}
.eyebrow{font-size:.76rem;letter-spacing:.12em;font-weight:700;color:#5b6b7b;text-transform:uppercase}
.logo{display:inline-flex;align-items:center;justify-content:center;width:30px;height:30px;border-radius:8px;background:#1f4e79;color:#fff;font-weight:800;font-size:.95rem;letter-spacing:0;position:relative;margin-right:10px;vertical-align:middle}
.logo:after{content:"";position:absolute;right:-3px;bottom:-3px;width:11px;height:11px;border-radius:50%;background:#2e8b3d;border:2px solid #fff}
.hdr{display:flex;align-items:center;margin-bottom:.4rem}
.ttl{font-size:1.9rem;font-weight:800;line-height:1.15;color:var(--ink);margin:.1rem 0 .3rem}
h1.ttl{padding:0}
[data-testid="stMain"] h2{font-size:1.25rem;font-weight:700;padding:.7rem 0 .25rem}
[data-testid="stHeaderActionElements"]{display:none}
.mobhint{display:none;font-size:.8rem;color:#33424f;background:#eef4fb;border:1px solid #b9cfe6;border-radius:8px;padding:6px 10px;margin:.2rem 0 .5rem}
.banner{border:1px solid #f0d9a8;background:#fff8e6;color:#6b4a00;border-radius:6px;padding:5px 12px;font-size:.78rem;font-weight:700;letter-spacing:.05em;text-transform:uppercase;margin:.2rem 0 .6rem}
.badge{display:inline-block;padding:2px 9px;border-radius:10px;font-size:.78rem;font-weight:700;margin-right:4px;color:#fff}
.b-syn{background:#7a4fb5}.b-loc{background:#2e7d32}.b-sim{background:#1565c0}.b-demo{background:#9a5b00}.b-none{background:#6b7785}.b-bad{background:#b3261e}.b-ok{background:#2e7d32}.b-warn{background:#9a5b00}
.card{border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:#fff;min-height:150px}
.card.active{border-color:#1f4e79;background:#eef4fb;box-shadow:0 0 0 1px #1f4e79 inset}
.card h4{margin:.1rem 0 .35rem;font-size:1rem}
.card .lead{font-size:.78rem;font-weight:700;color:#1f4e79;text-transform:uppercase;letter-spacing:.06em}
.card p{font-size:.84rem;color:#33424f;margin:.2rem 0}
.stagebar{font-size:.76rem;letter-spacing:.1em;font-weight:700;color:#5b6b7b;text-transform:uppercase}
.step{display:inline-block;padding:4px 10px;border-radius:14px;font-size:.8rem;font-weight:700;margin:2px 3px 2px 0;border:1px solid var(--line);background:#fff;color:#33424f}
.step.on{background:#1f4e79;color:#fff;border-color:#1f4e79}.step.done{background:#e8f5e9;border-color:#2e7d32;color:#1b5e20}
.pill{display:inline-block;padding:1px 8px;border-radius:9px;font-size:.78rem;font-weight:700;background:#e3f0fb;color:#0b4a82;margin-right:4px}
.pill.rev{background:#e8f5e9;color:#1b5e20}.pill.irr{background:#fde7e7;color:#8c1d18}
.foot{font-size:.8rem;color:#5b6b7b;border-top:1px solid var(--line);margin-top:2rem;padding-top:.6rem}
.chip{display:inline-block;border:1px solid #b9cfe6;color:#1f4e79;background:#fff;border-radius:6px;padding:3px 9px;font-size:.78rem;margin:2px 4px 2px 0}
.small{font-size:.8rem;color:#5b6b7b}
.legend{border:1px solid var(--line);border-radius:8px;background:#fff;padding:6px 10px;margin:.3rem 0 .6rem}
[data-testid="stGraphVizChart"]{overflow-x:auto;border:1px solid var(--line);border-radius:10px;background:#fff;padding:4px}
[data-testid="stGraphVizChart"] svg{max-width:none}
.stMarkdown table{display:block;overflow-x:auto;max-width:100%}
.stTabs [data-baseweb="tab-list"]{overflow-x:auto;scrollbar-width:thin}
.stTabs [data-baseweb="tab"]{white-space:nowrap}
.stButton button p,.stDownloadButton button p{white-space:normal;overflow-wrap:anywhere}
[data-testid="stSelectbox"] div[data-baseweb="select"] *{overflow-wrap:anywhere}
@media (max-width:900px){
 .block-container{padding:3.4rem 1rem 3rem;max-width:100%}
 [data-testid="stGraphVizChart"] svg{min-width:480px}
}
@media (max-width:640px){
 .mobhint{display:block}
 [role="tab"],[data-testid="stExpander"] summary,[data-baseweb="select"]>div,[data-baseweb="input"]{min-height:44px}
 .block-container{padding:3.2rem .7rem 3rem}
 .ttl{font-size:1.3rem}
 .eyebrow{font-size:.75rem;letter-spacing:.06em}
 .banner{font-size:.75rem;letter-spacing:.02em;padding:5px 8px}
 .card{min-height:0;padding:10px 11px}
 .step{font-size:.75rem;padding:3px 7px}
 .badge{font-size:.75rem;padding:2px 7px}
 .foot{font-size:.75rem}
 [data-testid="stMetricValue"]{font-size:1.15rem}
 [data-testid="stMetricLabel"]{font-size:.72rem}
 .stButton>button,.stDownloadButton>button{width:100%;min-height:44px}
 [data-testid="stHorizontalBlock"]{gap:.5rem}
 [data-testid="stGraphVizChart"] svg{min-width:640px}
 h1{font-size:1.5rem}h2{font-size:1.25rem}h3,h4{font-size:1.05rem}
}
</style>"""

BADGES = {"SYNTHETIC_FIXTURE": ("Synthetic fixture", "b-syn"), "EXECUTED_LOCAL_SANDBOX": ("Locally executed", "b-loc"), "DEMO_APPROVAL": ("DEMO approval", "b-demo"),
          "HUMAN_APPROVAL": ("Human approval", "b-loc"), "SIMULATED": ("Simulated clock", "b-sim"), "NOT_VERIFIED": ("Not verified", "b-none"),
          "LIVE_MODEL_EXECUTION": ("Live model", "b-bad"), "EXTERNAL": ("Live interfaces reached: 0", "b-none"), "MODELLED": ("Modelled, not tenant-verified", "b-none")}


def badge(k, text=None, cls=None):
    t, c = BADGES.get(k, (k, "b-none"))
    return f'<span class="badge {cls or c}">{text or t}</span>'


def badges(*ks):
    st.markdown("".join(badge(k) for k in ks), unsafe_allow_html=True)


def pill(t, cls=""):
    return f'<span class="pill {cls}">{t}</span>'


# ---------------------------------------------------------------- session / context
def init():
    ss = st.session_state
    keys = C.keys()
    ss.setdefault("user", "owner.finance")
    ss.setdefault("sid", os.urandom(5).hex())
    ss.setdefault("guided", True)
    ss.setdefault("tech", False)
    ss.setdefault("preset", "D")
    ss.setdefault("focus", PRESETS["D"][1])
    ss.setdefault("rid", None)
    ss.setdefault("last", None)
    return keys


def api(method, path, body=None, role=None, quiet=False):
    """API call. In guided mode the persona holding `role` performs it (DEMO); otherwise the selected persona does, and may be rejected."""
    keys = C.keys()
    ss = st.session_state
    persona = ROLE_PERSONA.get(role) if (ss.guided and role) else ss.user
    try:
        r = C.call(method, path, keys.get(persona, ""), body)
        if method != "GET":
            ss.last = {"persona": persona, "path": path, "guided": bool(ss.guided and role)}
        return r
    except C.ApiError as e:
        if not quiet:
            b = e.body if isinstance(e.body, dict) else {}
            st.error(f"Rejected by the control plane as **{persona}**: `{b.get('code', e.status)}` — {b.get('msg', '')}")
        return None
    except Exception as e:
        st.error(f"Control plane unreachable: {type(e).__name__}")
        return None


@st.cache_data(ttl=3, show_spinner=False)
def _get(path, key):
    return C.call("GET", path, key)


def get(path, quiet=False, fresh=False):
    keys = C.keys()
    try:
        if fresh:
            return C.call("GET", path, keys.get(st.session_state.user, ""))
        return _get(path, keys.get(st.session_state.user, ""))
    except Exception as e:
        if not quiet:
            st.error(f"Control plane unreachable: {type(e).__name__}")
        return None


def refresh():
    _get.clear()


def last_action_note():
    l = st.session_state.get("last")
    if l:
        st.caption(f"Last action `{l['path']}` performed as **{l['persona']}** ({'guided DEMO persona' if l['guided'] else 'selected persona'}).")


# ---------------------------------------------------------------- layout
def header(crumb, title, subtitle=None):
    st.markdown(f'<div class="eyebrow"><span class="logo">A</span>HOME / ALDW / {crumb}</div>', unsafe_allow_html=True)
    st.markdown(f'<h1 class="ttl">{title}</h1>', unsafe_allow_html=True)
    st.markdown('<div class="mobhint">Tap <b>»</b> at the top-left to open the menu: retirement journey, build, operate, architecture.</div>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<div class="small">{subtitle}</div>', unsafe_allow_html=True)
    st.markdown('<div class="banner">Synthetic data · no live SAP / Salesforce / cloud connection · live model inference on hold · simulated business calendar' + (" · hosted private sandbox" if C.HOSTED else "") + '</div>', unsafe_allow_html=True)


def footer():
    s = get("/health", quiet=True) or {}
    st.markdown(f'<div class="foot"><span class="badge b-sim" style="background:#1f4e79">{BRAND["version"]}</span> <b>{BRAND["disclaimer"]}</b> · {BRAND["footer_owner"]} · '
                f'mode {s.get("mode", "?")} · simulated date {str(s.get("sim_time", ""))[:10]}</div>', unsafe_allow_html=True)


def stage_header(n):
    stg = JOURNEY[n - 1]
    pl = PRESETS[st.session_state.preset]
    focus = st.session_state.get(f"s{n}_agent") or st.session_state.focus      # the user's own selection on this stage wins over the not-yet-updated focus
    header(f"RETIREMENT JOURNEY / STAGE {n}", stg["title"])
    st.markdown(f'<div class="stagebar">STAGE {n} OF {len(JOURNEY)} · LEAD: {stg["lead"]} · SUPPORTED BY: {stg["support"]} · SCENARIO {st.session_state.preset} · FOCUS {focus}</div>', unsafe_allow_html=True)
    st.markdown(f"**{stg['question']}**  \n<span class='small'>You get: {stg['gets']}</span>", unsafe_allow_html=True)
    stepper(n)
    with st.expander("How this stage works · this scenario", expanded=False):
        c1, c2 = st.columns([3, 2])
        with c1:
            st.markdown("<div class='eyebrow'>How it is done</div>", unsafe_allow_html=True)
            for h in stg["how"]:
                st.markdown(f"- {h}")
        with c2:
            st.markdown("<div class='eyebrow'>This scenario</div>", unsafe_allow_html=True)
            st.markdown(f"**{pl[0]}** — {pl[2]}")


def callout(msg, kind="info"):
    """'What next' cue shown at the top of a stage: what to do, and which persona performs it."""
    getattr(st, kind)(msg, icon=":material/arrow_forward:" if kind == "info" else None)


def stepper(cur):
    h = ""
    for s in JOURNEY:
        cls = "on" if s["n"] == cur else ("done" if s["n"] < cur else "")
        h += f'<span class="step {cls}">{s["n"]} {s["short"]}</span>'
    st.markdown(h, unsafe_allow_html=True)


def next_button(n, label=None):
    if n < len(JOURNEY):
        nxt = JOURNEY[n]
        if st.button(label or f"Continue to stage {nxt['n']}: {nxt['title']} →", key=f"next{n}", type="primary"):
            st.switch_page(f"spaces/journey_{nxt['n']}.py")


def kpis(items):
    """Metric row. On phones the metrics are laid out two per row instead of one tall stack."""
    n = 2 if is_mobile() else len(items)
    for i in range(0, len(items), n):
        row = items[i:i + n]
        for c, (k, v) in zip(st.columns(len(row)), row):
            c.metric(k, v)


def is_mobile() -> bool:
    """Phone/tablet heuristic from the request User-Agent (server side), overridable with ?m=1 / ?m=0 for testing."""
    import re
    try:
        q = st.query_params.get("m")
        if q in ("1", "0"):
            return q == "1"
        ua = st.context.headers.get("User-Agent", "") or ""
    except Exception:
        return False
    return bool(re.search(r"Mobi|Android|iPhone|iPod|iPad", ua))


def diagram(dot, caption=None, container=None):
    """Render a Graphviz diagram with its legend; vertical layout is chosen by the caller via `D.*(..., vertical=is_mobile())`."""
    (container or st).graphviz_chart(dot, use_container_width=True)
    if container is None and is_mobile():
        st.caption("Swipe sideways inside the diagram to pan.")
    if container is None:
        import diagrams as D
        st.markdown(D.legend_html(), unsafe_allow_html=True)
        if caption:
            st.caption(caption)
        with st.expander("Text description of this diagram (for screen readers)"):
            st.markdown(D.describe(dot))


def df(rows, cols=None, height=None):
    d = pd.DataFrame(rows)
    if d.empty:
        st.caption("— none —")
        return
    if cols:
        d = d[[c for c in cols if c in d.columns]]
    kw = {"height": height} if height else {}
    st.dataframe(d, use_container_width=True, hide_index=True, **kw)


def action_panel(authority, prereq, effect):
    if st.session_state.tech:
        with st.expander("Authority · prerequisites · expected effect"):
            st.markdown(f"**Authority:** {authority}  \n**Prerequisites:** {prereq}  \n**Expected effect:** {effect}")


def tech():
    """Progressive disclosure flag ('Technical details' toggle)."""
    return bool(st.session_state.tech)

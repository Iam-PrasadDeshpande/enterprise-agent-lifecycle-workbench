"""ALDW v0.3 - Agent Lifecycle Cockpit. Presentation only: every action goes through the control-plane API, which enforces roles server-side.
Structure: grouped sidebar (Start / Retirement journey / Build / Operate / Architecture / Reference), global context (scenario, guided mode,
technical details), one stage template for the journey, deterministic read-only advisor on Home."""
import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as U
from content import BRAND, PRESETS

st.set_page_config(page_title="ALDW · Agent Lifecycle Cockpit", layout="wide", page_icon="🛡️", initial_sidebar_state="auto")
st.markdown(U.CSS, unsafe_allow_html=True)
import client as _C
from aldw.domain import Denied
try:
    keys = U.init()
except Denied as e:                                   # hosted capacity cap reached
    st.title("ALDW · Agent Lifecycle Cockpit")
    st.warning(f"All demo sandboxes are busy right now ({e.msg}). Each visitor gets a private sandbox; please retry in a few minutes.")
    st.stop()

pages = {
    "Start": [st.Page("spaces/home.py", title="My Home", icon=":material/home:", url_path="home", default=True),
              st.Page("spaces/demo.py", title="Demo videos", icon=":material/smart_display:", url_path="demo")],
    "Retirement journey": [st.Page("spaces/journey_1.py", title="1 Understand footprint", icon=":material/travel_explore:", url_path="journey-1"),
                           st.Page("spaces/journey_2.py", title="2 Plan & approve", icon=":material/fact_check:", url_path="journey-2"),
                           st.Page("spaces/journey_3.py", title="3 Execute", icon=":material/play_circle:", url_path="journey-3"),
                           st.Page("spaces/journey_4.py", title="4 Verify & reconcile", icon=":material/verified:", url_path="journey-4"),
                           st.Page("spaces/journey_5.py", title="5 Close & follow up", icon=":material/task_alt:", url_path="journey-5")],
    "Build": [st.Page("spaces/build.py", title="Agent lifecycle", icon=":material/construction:", url_path="build")],
    "Operate": [st.Page("spaces/operate.py", title="Run, simulate, assure", icon=":material/monitoring:", url_path="operate")],
    "Architecture": [st.Page("spaces/live_run.py", title="Live run", icon=":material/lan:", url_path="live-run"),
                     st.Page("spaces/architecture.py", title="Complete architecture", icon=":material/schema:", url_path="architecture")],
    "Reference": [st.Page("spaces/reference.py", title="Research & standards", icon=":material/menu_book:", url_path="reference")],
}
nav = st.navigation(pages)

with st.sidebar:
    st.divider()
    st.markdown(f'<div class="eyebrow">Context</div>', unsafe_allow_html=True)
    ss = st.session_state
    lab = {k: f"{k} · {v[0]}" for k, v in PRESETS.items()}
    sel = st.selectbox("Scenario", list(PRESETS), index=list(PRESETS).index(ss.preset), format_func=lambda k: lab[k], help="Technology scenario: sets the agent in focus across the journey.")
    if sel != ss.preset:
        ss.preset, ss.focus, ss.rid = sel, PRESETS[sel][1], None
        st.rerun()
    st.caption(PRESETS[ss.preset][2])
    ss.guided = st.toggle("Guided mode", value=ss.guided, help="On: each action is performed by the persona that holds the required role (DEMO). Off: you act as the selected persona and the server may reject you.")
    ss.tech = st.toggle("Technical details", value=ss.tech, help="Show authority/prerequisite panels, raw JSON and dependency edges.")
    personas = sorted(keys) or ["-"]
    ss.user = st.selectbox("Acting persona (DEMO)", personas, index=personas.index(ss.user) if ss.user in personas else 0, disabled=ss.guided,
                           help="Demo identity, not enterprise authorization.")
    st.markdown(U.badge("DEMO_APPROVAL") + U.badge("SIMULATED") + U.badge("EXTERNAL"), unsafe_allow_html=True)
    st.caption(f"{BRAND['name']} {BRAND['version']} · {BRAND['build']}")
    if _C.HOSTED:
        from aldw import hosted
        st.info("Hosted demo: you have a **private sandbox** (in-process simulated workers, synthetic data). Nothing is shared with other visitors; it is discarded after about two hours.")
        if st.button("Reset my sandbox"):
            hosted.close(st.session_state.get("_aldw_sandbox", {}).get("sid", ""))
            for k in [k for k in st.session_state if k not in ("user", "sid", "guided", "tech", "preset")]:
                del st.session_state[k]
            st.session_state.focus = PRESETS[st.session_state.preset][1]
            st.cache_data.clear()
            st.rerun()
    if not keys:
        st.error("Control-plane keys not found. Start with scripts/run_stack.py")

nav.run()

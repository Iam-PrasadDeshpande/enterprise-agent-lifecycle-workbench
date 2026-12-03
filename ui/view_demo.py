"""Demo page: the recorded walkthroughs (synthetic data, desktop app recorded live) with narration text."""
from pathlib import Path
import streamlit as st
import common as U

MEDIA = Path(__file__).resolve().parent / "media"
VIDEOS = [("ALDW_Summary_LinkedIn.mp4", "3-minute summary", "All capabilities in three minutes: owners, gates and signals, economics, footprint, notice and approvals, execution, verification, independent closure, evidence."),
          ("ALDW_Full_Demo.mp4", "Full walkthrough (about 27 minutes)", "Every scenario live, from onboarding to retirement: registration, gates, promotion refusal, deployment, emergency suspend, finance retirement with dependants, failures and edge cases, and the phone layout. Subtitles included.")]


def render():
    U.header("START / DEMO", "Demo videos")
    st.info("Screen recordings of this app with an offline synthetic voice. Data is synthetic, the calendar is simulated, and no live SAP, Salesforce, Microsoft or cloud system is contacted. "
            "The footage predates the latest UX polish, so small visual differences are expected.")
    st.markdown("**The message:** retiring an AI agent is not a technical switch-off. It is a business decision with technical consequences: someone is accountable, someone depends on it, money may be owed, access must disappear everywhere, and an auditor must see proof.")
    shown = 0
    for fn, title, blurb in VIDEOS:
        p = MEDIA / fn
        if not p.exists():
            continue
        shown += 1
        st.subheader(title); st.caption(blurb); st.video(str(p), subtitles=str(p.with_suffix(".srt")) if p.with_suffix(".srt").exists() else None)
    if not shown:
        st.warning("The demo videos are not bundled in this deployment.")

"""Replay-only public showcase (NOT deployed). Reads showcase/replay/replay.json only: no API, DB, workers, MCP or credentials."""
import json
from pathlib import Path
import pandas as pd
import streamlit as st
st.set_page_config(page_title="ALDW replay showcase", layout="wide")
B = json.loads((Path(__file__).parent / "replay" / "replay.json").read_text(encoding="utf8"))
st.title("ALDW - replay showcase")
st.error("REPLAY ONLY: pre-recorded local sandbox runs on synthetic data with a SIMULATED calendar. Not live. No lifecycle controls are available here. Built " + B["built_utc"][:19] + "Z")
name = st.selectbox("Scenario", list(B["runs"]), format_func=lambda k: f"{k} - {B['catalog'][k]}")
r = B["runs"][name]
(st.success if r["passed"] else st.error)(f"{'PASSED' if r['passed'] else 'FAILED'} at recording time - {len(r['steps'])} checks - evidence class {r['evidence_class']} - {r['runtime']}")
st.dataframe(pd.DataFrame(r["steps"]), use_container_width=True, hide_index=True)
if B.get("acceptance"):
    st.subheader("Acceptance criteria (as recorded)"); st.caption(str(B["acceptance"]["summary"]))
    st.dataframe(pd.DataFrame(B["acceptance"]["rows"])[["id", "requirement", "actual_result", "limitations"]], use_container_width=True, hide_index=True)

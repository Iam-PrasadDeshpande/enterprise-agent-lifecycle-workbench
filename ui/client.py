"""Control-plane client. Two transports, same contract:
 * HTTP  (ALDW_API set)  - local stack: the UI talks to the API process.
 * HOSTED (no ALDW_API)  - single-process hosting (Streamlit Community Cloud): each browser session gets its own isolated in-process sandbox.
The UI has NO database access and no lifecycle logic in either mode."""
import json
import os
import sys
from pathlib import Path
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # repo root, so `aldw` imports work wherever the entry file lives

API = os.environ.get("ALDW_API")
KEYFILE = os.environ.get("ALDW_KEYFILE", "artifacts/aldw.db.users.json")
HOSTED = not API


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"{status} {body}")
        self.status, self.body = status, body


def _session():
    """Hosted mode: the visitor's private sandbox (created on first use)."""
    import streamlit as st
    from aldw import hosted
    s = st.session_state.get("_aldw_sandbox")
    if s is None or s["sid"] not in hosted._live:
        s = hosted.open_session()
        st.session_state["_aldw_sandbox"] = s
    return s


def keys() -> dict:
    if HOSTED:
        return _session()["keys"]
    p = Path(KEYFILE)
    return json.loads(p.read_text()) if p.exists() else {}


def call(method, path, user_key, json_body=None, timeout=120):
    if HOSTED:
        from aldw import hosted
        status, body = hosted.call(_session(), method, path, user_key, json_body)
    else:
        r = httpx.request(method, API + path, headers={"X-ALDW-Key": user_key}, json=json_body, timeout=timeout)
        status = r.status_code
        try:
            body = r.json()
        except Exception:
            body = r.text
    if status >= 400:
        raise ApiError(status, body)
    return body

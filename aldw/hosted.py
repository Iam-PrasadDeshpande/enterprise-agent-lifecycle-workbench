"""Hosted profile for single-process platforms (Streamlit Community Cloud).
Every visitor session gets its OWN isolated sandbox: a private SQLite estate in a temp dir, the real control-plane app, in-process simulated
workers (no MCP protocol, no OS worker processes), and an in-process HTTP client. Sessions cannot see or affect each other (AC34/AC43);
a global session cap and TTL sweep bound resources. No secrets, no external systems, no credentials."""
from __future__ import annotations
import shutil, tempfile, threading, time, uuid
from pathlib import Path
from fastapi.testclient import TestClient
from .api import create_app
from .domain import Denied

MAX_SESSIONS = 40          # concurrent isolated sandboxes per server process
TTL_SECONDS = 2 * 3600     # sandboxes older than this are swept
IDLE_SECONDS = 10 * 60     # when the cap is reached, sandboxes idle longer than this are reclaimed (a closed browser tab never says goodbye)
ROOT = Path(tempfile.gettempdir()) / "aldw_hosted"
_lock = threading.Lock()
_live: dict[str, dict] = {}


def _sweep(now=None):
    now = now or time.time()
    for sid, s in list(_live.items()):
        if now - s["created"] > TTL_SECONDS:
            close(sid)
    if ROOT.exists():                                   # leftovers from a previous process
        for d in ROOT.iterdir():
            if d.name not in _live and now - d.stat().st_mtime > TTL_SECONDS:
                shutil.rmtree(d, ignore_errors=True)


def open_session(sid: str | None = None) -> dict:
    """Create an isolated sandbox. Raises Denied('HOSTED_CAPACITY') when the cap is reached."""
    with _lock:
        _sweep()
        if len(_live) >= MAX_SESSIONS:                  # reclaim the least-recently-used idle sandboxes before refusing a visitor
            for sid_, s_ in sorted(_live.items(), key=lambda kv: kv[1]["last"]):
                if len(_live) < MAX_SESSIONS or time.time() - s_["last"] < IDLE_SECONDS:
                    break
                close(sid_)
        if len(_live) >= MAX_SESSIONS:
            raise Denied("HOSTED_CAPACITY", f"{MAX_SESSIONS} sandboxes are in use; try again in a few minutes")
        sid = sid or uuid.uuid4().hex[:12]
        d = ROOT / sid
        d.mkdir(parents=True, exist_ok=True)
        app = create_app(d / "aldw.db", mode="INPROC", mcp_url=None)
        s = {"sid": sid, "dir": str(d), "app": app, "client": TestClient(app), "keys": dict(app.state.platform.keys), "created": time.time(), "last": time.time()}
        s["keys"] = {v: k for k, v in app.state.platform.keys.items()}     # persona -> key
        _live[sid] = s
        return s


def close(sid: str):
    s = _live.pop(sid, None)
    if s:
        try:
            s["client"].close()
        except Exception:
            pass
        shutil.rmtree(s["dir"], ignore_errors=True)


def active() -> int:
    return len(_live)


def call(session: dict, method: str, path: str, key: str, body=None):
    """Same contract as the HTTP client: returns (status_code, json_or_text)."""
    session["last"] = time.time()
    r = session["client"].request(method, path, headers={"X-ALDW-Key": key}, json=body)
    try:
        return r.status_code, r.json()
    except Exception:
        return r.status_code, r.text

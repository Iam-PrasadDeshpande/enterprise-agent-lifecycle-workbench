"""Hosted profile (Streamlit Community Cloud): per-session isolation, capacity cap, TTL sweep, no external access. Supports AC34/AC41-AC43."""
import time
import pytest
from aldw import hosted
from aldw.domain import Denied
from aldw.driver import actor


@pytest.fixture(autouse=True)
def clean():
    for sid in list(hosted._live):
        hosted.close(sid)
    yield
    for sid in list(hosted._live):
        hosted.close(sid)


def j(s, method, path, persona, body=None):
    return hosted.call(s, method, path, s["keys"][persona], body)


@pytest.mark.ac("ALDW-X13", "AC34", "AC43")
def test_hosted_sessions_are_isolated_and_cannot_use_each_others_keys():
    a, b = hosted.open_session(), hosted.open_session()
    assert a["dir"] != b["dir"] and a["keys"] != b["keys"]
    st, r = j(a, "POST", "/retirements", "owner.finance", {"scope_type": "AGENT", "target": "A006", "reason": "iso"})
    assert st == 200
    assert j(a, "GET", "/retirements", "auditor")[1] and not j(b, "GET", "/retirements", "auditor")[1]        # b sees none of a's work
    st, _ = hosted.call(b, "GET", "/estate", a["keys"]["auditor"])                                          # a's key against b's sandbox
    assert st == 401
    j(a, "POST", "/agents/A006/suspend", "sec.reviewer", {"reason": "x"})
    assert j(a, "GET", "/agents", "auditor")[1][5]["suspended"] is True and j(b, "GET", "/agents", "auditor")[1][5]["suspended"] is False


@pytest.mark.ac("ALDW-X13", "AC43")
def test_hosted_capacity_cap_and_ttl_sweep(monkeypatch):
    monkeypatch.setattr(hosted, "MAX_SESSIONS", 2)
    s1, s2 = hosted.open_session(), hosted.open_session()
    with pytest.raises(Denied) as e:
        hosted.open_session()
    assert e.value.code == "HOSTED_CAPACITY"
    monkeypatch.setattr(hosted, "TTL_SECONDS", -1)           # everything is now older than the TTL
    s3 = hosted.open_session()                               # sweep frees the expired sandboxes first
    assert s1["sid"] not in hosted._live and s2["sid"] not in hosted._live and s3["sid"] in hosted._live
    import os, sys
    if sys.platform != "win32":                              # Windows keeps SQLite files locked until the interpreter exits; the next sweep retries
        assert not os.path.exists(s1["dir"])                 # sandbox files are deleted, not just forgotten


@pytest.mark.ac("ALDW-X13", "AC41", "AC42")
def test_hosted_sandbox_is_inprocess_and_labelled_and_enforces_roles():
    s = hosted.open_session()
    st, h = j(s, "GET", "/health", "auditor")
    assert h["mode"] == "INPROC" and h["mcp"] is None                      # no OS worker processes, no MCP server
    assert all(d["runtime_mode"] == "INPROC" and d["pid"] is None for d in j(s, "GET", "/deployments", "auditor")[1])
    assert j(s, "POST", "/retirements", "auditor", {"scope_type": "AGENT", "target": "A001", "reason": "x"})[0] == 403    # roles still enforced server-side
    assert j(s, "POST", "/execute/A001", "exec.operator", {"agent_id": "A001"})[1]["transport"].startswith("INPROC")
    assert j(s, "POST", "/execute/A001", "exec.operator", {"agent_id": "A001", "mode": "LIVE_MODEL"})[0] in (403, 422)    # live inference stays denied


@pytest.mark.ac("ALDW-X13", "AC43")
def test_hosted_reclaims_idle_sandboxes_at_capacity_but_never_active_ones(monkeypatch):
    monkeypatch.setattr(hosted, "MAX_SESSIONS", 2)
    monkeypatch.setattr(hosted, "IDLE_SECONDS", 60)
    a, b = hosted.open_session(), hosted.open_session()
    with pytest.raises(Denied):                              # both are fresh: nobody is evicted
        hosted.open_session()
    a["last"] -= 120                                         # a has been idle for two minutes (abandoned tab)
    c = hosted.open_session()
    assert a["sid"] not in hosted._live and b["sid"] in hosted._live and c["sid"] in hosted._live

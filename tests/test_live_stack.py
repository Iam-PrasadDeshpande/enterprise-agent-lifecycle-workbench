"""Real-process integration: shared MCP server (official SDK, streamable-http) + one OS worker process per deployment."""
import json, urllib.request, urllib.error
import pytest
from aldw.stack import Stack
from aldw import retire as R, runtime
from aldw.domain import Denied
from aldw.enforce import issue_token, replay_token, parse_token
from aldw.runtime import LocalSandboxAdapter, pid_alive, port_open
from aldw.driver import actor, drive_retirement, run_to_closure, A001_ACK


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    st = Stack(tmp_path_factory.mktemp("live") / "live.db").start()
    yield st
    st.stop()


def post(port, token, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/run", data=json.dumps(body or {}).encode(),
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.mark.ac("AC06")
def test_all_workloads_execute_via_real_worker_http_and_mcp(stack):
    s = stack.store
    tok = issue_token(s, "ID-OPS")
    for aid, dep in [("A001", "DEP-A001-V1"), ("A002", "DEP-A002-V1"), ("A003", "DEP-A003-V1")]:
        d = s.data("deployment", dep)
        assert d["runtime_mode"] == "PROCESS" and pid_alive(d["pid"]) and port_open(d["port"])
        code, body = post(d["port"], tok)
        assert code == 200, body
        assert body["transport"].startswith("MCP_PROTOCOL"), body["transport"]
        assert body["result"]["agent"] == aid
    assert body["result"]["a2a_peer"]["status"] == "OK"        # A003 -> A002 real HTTP A2A call


@pytest.mark.ac("AC40")
def test_fixture_model_execution_is_labelled_not_live(stack):
    s = stack.store; tok = issue_token(s, "ID-OPS")
    code, body = post(s.data("deployment", "DEP-A002-V1")["port"], tok, {"mode": "FIXTURE_MODEL"})
    assert code == 200 and body["evidence_class"] == "SYNTHETIC_FIXTURE" and body["model"] == "fixture-model/1"
    code, body = post(s.data("deployment", "DEP-A002-V1")["port"], tok, {"mode": "LIVE_MODEL"})
    assert code == 403 and body["code"] == "LIVE_MODEL_DEFERRED_NOT_AUTHORIZED"


@pytest.mark.ac("AC10")
def test_mcp_rejects_revoked_credential_even_with_established_signature(stack):
    s = stack.store
    tok = issue_token(s, "ID-EXT-CLOSE")
    t = runtime.MCPTools(stack.mcp_url, tok, "-")
    assert len(t.call("get_purchase_orders", {})) == 8
    from aldw.enforce import revoke_grant
    revoke_grant(s, "GRANT-EXT-CLOSE", "test revoke", security=True)
    with pytest.raises(Denied):
        t.call("get_purchase_orders", {})
    assert any(o["outcome"].startswith("DENY:") and o["caller"] == "ID-EXT-CLOSE" for o in s.observations())
    with pytest.raises(Denied):
        issue_token(s, "ID-EXT-CLOSE")


@pytest.mark.ac("AC07", "AC08", "AC09", "AC11", "AC12", "AC10", "AC41")
def test_full_retirement_of_a001_on_real_processes(stack):
    s = stack.store
    s.update("grant", "GRANT-EXT-CLOSE", status="ACTIVE", security_revoked=False); s.update("identity", "ID-EXT-CLOSE", status="ACTIVE")
    env = R.Env(s, LocalSandboxAdapter(s, "PROCESS", stack.mcp_url), stack.mcp_url)
    a1 = s.data("deployment", "DEP-A001-V1"); old_pid, old_port = a1["pid"], a1["port"]
    rid = drive_retirement(s, env, "AGENT", "A001", ack=A001_ACK)
    # cached endpoint during brownout: worker still alive but must refuse (direct endpoint bypass)
    out = R.run(s, actor("exec.operator"), rid, env)
    assert out["waiting"] == "BROWNOUT_IN_PROGRESS"
    assert pid_alive(old_pid) and port_open(old_port)
    code, body = post(old_port, issue_token(s, "ID-OPS"))
    assert code == 403 and body["code"] in ("AGENT_NOT_ADMITTING", "ADMISSION_CLOSED"), body
    out = run_to_closure(s, env, rid)
    assert out["state"] == "VERIFYING", out
    ver = s.data("retirement", rid)["verification"]
    paths = {v["path"] for v in ver}
    assert {"gateway", "scheduler-queue", "cached-agent-token@tool-layer", "cached-agent-token@mcp-protocol"} <= paths and all(v["pass"] for v in ver)
    R.close(s, actor("validator.indep"), rid, env)
    # real process gone, port closed
    assert not pid_alive(old_pid) and not port_open(old_port)
    # survivors still run through the real stack
    for dep in ("DEP-A002-V1", "DEP-A003-V1"):
        d = s.data("deployment", dep)
        assert pid_alive(d["pid"]); assert post(d["port"], issue_token(s, "ID-OPS"))[0] == 200
    assert env.run_external()["purchase_orders"] == 8
    # shared MCP still operational for the external consumer
    assert runtime.MCPTools(stack.mcp_url, issue_token(s, "ID-EXT-DASH"), "-").call("get_goods_receipts", {})

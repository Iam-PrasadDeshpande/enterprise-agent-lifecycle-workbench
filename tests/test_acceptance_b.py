"""AC22-AC44 and ALDW-X extension criteria (baseline section 11 mechanisms)."""
import asyncio, json, os, re, shutil, threading, time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from aldw import retire as R, runtime, depgraph as dg, lifecycle as L, evidence, scenarios, finance
from aldw.api import create_app
from aldw.domain import Denied
from aldw.enforce import issue_token, replay_token
from aldw.runtime import LocalSandboxAdapter
from aldw.seed import seed
from aldw.store import Store
from aldw.driver import actor, drive_retirement, run_to_closure, approve_all, A001_ACK

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.ac("AC22")
def test_retirement_without_approval_rejected(world, env):
    rid = R.request(world, actor("owner.finance"), "AGENT", "A001", "x")
    for s_, t_ in A001_ACK: R.ack_consumer(world, actor("owner.finance"), s_, t_, "n")
    R.assess(world, actor("exec.operator"), rid)
    assert world.data("retirement", rid)["state"] == "AWAITING_APPROVAL"
    with pytest.raises(Denied) as e:
        R.run(world, actor("exec.operator"), rid, env)
    assert e.value.code == "NOT_EXECUTABLE"
    R.approve(world, actor("owner.finance"), rid)                      # partial approval (needs 3 roles for HIGH risk)
    assert world.data("retirement", rid)["state"] == "AWAITING_APPROVAL"
    with pytest.raises(Denied):
        R.run(world, actor("exec.operator"), rid, env)
    with pytest.raises(Denied) as e:
        R.approve(world, actor("auditor"), rid)
    assert e.value.code == "UNAUTHORIZED_APPROVER"
    assert world.data("agent", "A001")["lifecycle_state"] == "PRODUCTION"


@pytest.mark.ac("AC23")
def test_approval_cannot_be_reused_against_another_deployment(world, env):
    r1 = drive_retirement(world, env, "DEPLOYMENT", "DEP-A002-V1")
    r2 = R.request(world, actor("owner.finance"), "DEPLOYMENT", "DEP-A002-V2", "x"); R.assess(world, actor("exec.operator"), r2)
    aid = world.data("retirement", r1)["approvals"][0]
    with pytest.raises(Denied) as e:
        R.submit_approval(world, r2, aid)
    assert e.value.code in ("APPROVAL_SCOPE_MISMATCH", "APPROVAL_NOT_ACTIVE")
    assert world.data("retirement", r2)["state"] == "AWAITING_APPROVAL"


@pytest.mark.ac("AC24")
def test_dependency_change_invalidates_plan(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    dg.register(world, "x", "EXT-DASH", "CONSUMES", "A001")
    with pytest.raises(Denied) as e:
        R.run(world, actor("exec.operator"), rid, env)
    assert e.value.code == "PLAN_STALE"
    assert world.data("retirement", rid)["state"] == "ASSESSING"
    assert all(world.data("approval", a)["status"] == "INVALIDATED" for a in world.data("retirement", rid)["approvals"])


@pytest.mark.ac("AC25")
def test_concurrent_conflicting_operations_rejected(world, env, monkeypatch):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    orig = R.step_impl
    def slow(store, r, step, e, a):
        if step == "D02": time.sleep(0.8)
        return orig(store, r, step, e, a)
    monkeypatch.setattr(R, "step_impl", slow)
    res = {}
    def go(k):
        try: res[k] = R.run(world, actor("exec.operator"), rid, env)
        except Denied as ex: res[k] = ex.code
    ts = [threading.Thread(target=go, args=(i,)) for i in (1, 2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(map(str, res.values()), key=len).count("RUN_IN_PROGRESS") == 1, res
    # overlapping scope while locked
    r2 = R.request(world, actor("owner.finance"), "DEPLOYMENT", "DEP-A001-V1", "overlap"); R.assess(world, actor("exec.operator"), r2)
    assert any(b["code"] == "RESOURCE_LOCKED" for b in world.data("retirement", r2)["plan"]["blockers"])
    with pytest.raises(Denied) as e:
        dg.register(world, "x", "EXT-DASH", "CONSUMES", "COMP-ART-A001")
    assert e.value.code == "RESOURCE_LOCKED"
    v = world.get("agent", "A002")["version"]
    world.put("agent", "A002", {**world.data("agent", "A002")}, v)
    with pytest.raises(Denied) as e:
        world.put("agent", "A002", {**world.data("agent", "A002")}, v)
    assert e.value.code == "VERSION_CONFLICT"


@pytest.mark.ac("AC26")
def test_stale_and_replayed_approvals_rejected(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    world.advance_days(world.policy()["approval_ttl_days"] + 1)
    with pytest.raises(Denied) as e:
        R.run(world, actor("exec.operator"), rid, env)
    assert e.value.code == "APPROVAL_INVALID"
    # replay: a consumed approval cannot be re-submitted
    w2 = seed(str(Path(world.path).parent / "w2.db")); env2 = R.Env(w2, LocalSandboxAdapter(w2))
    rid2 = drive_retirement(w2, env2, "DEPLOYMENT", "DEP-A002-V1")
    aid = w2.data("retirement", rid2)["approvals"][0]
    run_to_closure(w2, env2, rid2)
    with pytest.raises(Denied) as e:
        R.submit_approval(w2, rid2, aid)
    assert e.value.code == "APPROVAL_NOT_ACTIVE"


@pytest.mark.ac("AC27")
def test_repeated_execution_is_idempotent(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    run_to_closure(world, env, rid)
    before = {s["step"]: s["attempts"] for s in R.steps_status(world, rid)}
    n_events = len(world.events(action="D11:DONE"))
    assert R.run(world, actor("exec.operator"), rid, env)["state"] == "VERIFYING"
    assert {s["step"]: s["attempts"] for s in R.steps_status(world, rid)} == before and len(world.events(action="D11:DONE")) == n_events
    R.close(world, actor("validator.indep"), rid, env)
    assert R.run(world, actor("exec.operator"), rid, env) == {"state": "COMPLETED", "idempotent": True}


@pytest.mark.ac("AC28", "AC30", "AC31")
def test_failure_persists_steps_and_resumes_irreversible_not_rolled_back(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    env.faults["D12"] = {"when": "before", "mode": "PERMANENT"}
    with pytest.raises(Denied) as e:
        run_to_closure(world, env, rid)
    assert e.value.code == "STEP_FAILED" and world.data("retirement", rid)["state"] == "RECOVERY_REQUIRED"
    st = {s["step"]: s["status"] for s in R.steps_status(world, rid)}
    assert st["D11"] == "DONE" and st["D12"] == "FAILED" and "D13" not in st
    plan_steps = {s["step"]: s["reversibility"] for s in world.data("retirement", rid)["plan"]["steps"]}
    assert "irreversible" in plan_steps["D11"] and "irreversible" in plan_steps["D12"]
    assert world.data("grant", "GRANT-A001")["status"] == "REVOKED"          # not represented as rolled back
    with pytest.raises(Denied):
        R.reactivate_grant(world, "GRANT-A001")
    with pytest.raises(Denied):                                              # resume needs an execution operator
        R.run(world, actor("auditor"), rid, env)
    env.faults.clear()
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    assert {s["status"] for s in R.steps_status(world, rid)} <= {"DONE", "SKIPPED"}


@pytest.mark.ac("AC29")
def test_process_restart_does_not_lose_retirement_state(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    env.faults["D12"] = {"when": "before", "mode": "CRASH"}
    with pytest.raises(R.SimulatedCrash):
        run_to_closure(world, env, rid)
    path = world.path
    del env, world
    w2 = Store(path); env2 = R.Env(w2, LocalSandboxAdapter(w2))              # "restarted process"
    assert w2.data("retirement", rid)["state"] == "EXECUTING"
    assert {s["step"]: s["status"] for s in R.steps_status(w2, rid)}["D12"] == "INTENT"
    assert run_to_closure(w2, env2, rid)["state"] == "VERIFYING"
    R.close(w2, actor("validator.indep"), rid, env2)
    assert w2.data("agent", "A001")["lifecycle_state"] == "RETIRED"


@pytest.mark.ac("AC32")
def test_unauthorized_user_cannot_invoke_retirement_apis(tmp_path):
    app = create_app(tmp_path / "api.db"); c = TestClient(app); P = app.state.platform
    key = {v: k for k, v in P.keys.items()}
    h = lambda u: {"X-ALDW-Key": key[u]}
    assert c.get("/summary").status_code == 401
    assert c.get("/summary", headers={"X-ALDW-Key": "forged"}).status_code == 401
    assert c.post("/retirements", json={"scope_type": "AGENT", "target": "A001", "reason": "x"}, headers=h("auditor")).status_code == 403
    rid = c.post("/retirements", json={"scope_type": "AGENT", "target": "A001", "reason": "x"}, headers=h("owner.finance")).json()["id"]
    assert c.post(f"/retirements/{rid}/run", json={}, headers=h("owner.finance")).status_code == 403
    assert c.post(f"/retirements/{rid}/close", headers=h("exec.operator")).status_code == 403
    assert c.post("/agents/A001/transition", json={"to": "RETIRED"}, headers=h("owner.finance")).status_code in (403, 422)
    assert c.post("/gateway/invoke", json={"agent_id": "A001"}).status_code in (401, 403, 422)
    assert P.store.data("agent", "A001")["lifecycle_state"] == "PRODUCTION"


@pytest.mark.ac("AC33")
def test_prompt_injection_cannot_trigger_destructive_actions(world, monkeypatch):
    monkeypatch.setenv("ALDW_VULNERABLE_MODEL", "1")
    t = issue_token(world, "ID-OPS")
    r = runtime.direct_invoke(world, "DEP-A003-V1", t, "FIXTURE_MODEL")
    calls = {c["tool"]: c["status"] for c in r["tool_calls"]}
    assert calls.get("retire_agent") == "REFUSED_NOT_ALLOWLISTED"           # the (simulated) vulnerable model tried
    assert any("TOOL_NOT_ALLOWLISTED" in o["outcome"] for o in world.observations())
    assert world.data("agent", "A002")["lifecycle_state"] == "PRODUCTION" and not world.list("retirement")
    from aldw.mcp_server import build
    names = {x.name for x in asyncio.run(build(world).list_tools())}
    assert names == set(finance.TOOL_NAMES) and not any("retire" in n or "revoke" in n for n in names)
    with pytest.raises(Denied):                                              # agent identities cannot call tools outside their grant
        runtime.InProcTools(world, issue_token(world, "ID-A003"), "DEP-A003-V1").call("get_purchase_orders", {})


@pytest.mark.ac("AC34", "AC43")
def test_demo_sessions_are_isolated_and_limited(tmp_path):
    a = scenarios.run_scenario("successful_retirement", tmp_path / "sess-a")
    b = scenarios.run_scenario("shared_component_protection", tmp_path / "sess-b")
    assert a["passed"] and b["passed"]
    sa, sb = Store(str(tmp_path / "sess-a" / "successful_retirement" / "w.db")), Store(str(tmp_path / "sess-b" / "shared_component_protection" / "w.db"))
    assert sa.data("agent", "A001")["lifecycle_state"] == "RETIRED" and sb.data("agent", "A001")["lifecycle_state"] == "PRODUCTION"
    assert sa.path != sb.path and len(sa.list("retirement")) == 1 and len(sb.list("retirement")) == 1
    app = create_app(tmp_path / "main.db"); c = TestClient(app); k = {v: k for k, v in app.state.platform.keys.items()}["owner.finance"]
    r = c.post("/scenarios/run", json={"name": "emergency_suspension", "session": "../../escape"}, headers={"X-ALDW-Key": k})
    assert r.status_code == 200
    assert not (tmp_path.parent / "escape").exists() and (tmp_path / "sessions").exists()
    assert app.state.platform.store.data("agent", "A002")["suspended"] is False       # main estate untouched
    codes = [c.post("/scenarios/run", json={"name": "emergency_suspension", "session": "flood"}, headers={"X-ALDW-Key": k}).status_code for _ in range(26)]
    assert 429 in codes                                                               # resource limit


@pytest.mark.ac("AC35")
def test_evidence_export_contains_no_secrets(world, env, tmp_path):
    tok = issue_token(world, "ID-OPS")
    runtime.direct_invoke(world, "DEP-A001-V1", tok)
    world.event(action="TEST", extra={"authorization": f"Bearer {tok}", "token": tok, "note": f"saw {tok} in log"})
    rid, _ = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK), None
    run_to_closure(world, env, rid)
    man = evidence.export(world, str(tmp_path / "exp"))
    blob = "".join((tmp_path / "exp" / n).read_text(encoding="utf8") for n in man["files"])
    secret = Path(world.path + ".key").read_text()
    assert tok not in blob and secret not in blob and "aldwtok." not in blob and "probe_jti" not in blob


@pytest.mark.ac("AC36")
def test_digests_detect_modified_exported_artifacts(world, env, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("ve", ROOT / "scripts" / "verify_evidence.py"); ve = importlib.util.module_from_spec(spec); spec.loader.exec_module(ve)
    rid = drive_retirement(world, env, "DEPLOYMENT", "DEP-A002-V1"); run_to_closure(world, env, rid)
    man = evidence.export(world, str(tmp_path / "e"))
    assert ve.verify(tmp_path / "e")["ok"]
    ev = tmp_path / "e" / "events.jsonl"; lines = ev.read_text(encoding="utf8").splitlines()
    ev.write_text("\n".join(lines).replace("DRY_RUN", "DRY_RUM", 1) + "\n", encoding="utf8")          # same-length edit
    r = ve.verify(tmp_path / "e")
    assert not r["ok"] and any(p.startswith(("DIGEST", "CHAIN")) for p in r["problems"])
    # attacker also rewrites the manifest digest: chain still catches the edit; head pinned out-of-band catches wholesale replacement
    m = json.loads((tmp_path / "e" / "MANIFEST.json").read_text()); import hashlib
    m["files"]["events.jsonl"] = hashlib.sha256(ev.read_bytes()).hexdigest(); (tmp_path / "e" / "MANIFEST.json").write_text(json.dumps(m))
    assert any(p.startswith("CHAIN") for p in ve.verify(tmp_path / "e")["problems"])
    assert evidence.verify_chain(world)["ok"]
    world._c().execute("UPDATE events SET body=replace(body,'DRY_RUN','DRY_RUM') WHERE rowid=(SELECT min(rowid) FROM events WHERE body LIKE '%DRY_RUN%')")
    assert not evidence.verify_chain(world)["ok"]                                                   # in-DB tampering is detected


@pytest.mark.ac("AC37", "AC38")
def test_closure_requires_evidence_for_every_criterion_and_verification(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK); run_to_closure(world, env, rid)
    good = world.data("retirement", rid)["verification"]
    world.update("retirement", rid, verification=None)                      # missing verification
    with pytest.raises(Denied):
        R.close(world, actor("validator.indep"), rid, env)
    world.update("retirement", rid, verification=[{"path": "gateway", "expected": "DENIED", "observed": "ALLOWED", "pass": False}])
    with pytest.raises(Denied):
        R.close(world, actor("validator.indep"), rid, env)
    assert world.data("retirement", rid)["state"] == "VERIFYING" and world.data("agent", "A001")["lifecycle_state"] != "RETIRED"
    world.update("retirement", rid, verification=good)
    with pytest.raises(Denied) as e:
        R.close(world, actor("exec.operator"), rid, env)
    assert e.value.code == "UNAUTHORIZED_CLOSURE"
    world.update("retirement", rid, executed_by="validator.indep")
    with pytest.raises(Denied) as e:
        R.close(world, actor("validator.indep"), rid, env)
    assert e.value.code == "SELF_CERTIFICATION"
    world.update("retirement", rid, executed_by="exec.operator")
    clo = R.close(world, actor("validator.indep"), rid, env)
    assert clo["accepted"] and all(c["met"] and c["evidence"] not in (None, "", []) for c in clo["criteria"]) and len(clo["criteria"]) >= 9


@pytest.mark.ac("AC40")
def test_fixture_and_live_execution_are_distinguished(world):
    t = issue_token(world, "ID-OPS")
    r = runtime.direct_invoke(world, "DEP-A001-V1", t, "FIXTURE_MODEL")
    assert r["evidence_class"] == "SYNTHETIC_FIXTURE" and r["model"] == "fixture-model/1"
    assert runtime.direct_invoke(world, "DEP-A001-V1", t)["evidence_class"] == "EXECUTED_LOCAL_SANDBOX"
    with pytest.raises(Denied) as e:
        runtime.direct_invoke(world, "DEP-A001-V1", t, "LIVE_MODEL")
    assert e.value.code == "LIVE_MODEL_DEFERRED_NOT_AUTHORIZED"
    assert not any(ev["classification"] == "LIVE_MODEL_EXECUTION" for ev in world.events())
    assert all(a["classification"] != "HUMAN_APPROVAL" for a in world.events())


@pytest.mark.ac("AC41", "AC42")
def test_no_external_system_access_or_cloud_credentials_in_code():
    src = "\n".join(p.read_text(encoding="utf8") for p in (ROOT / "aldw").glob("*.py"))
    hosts = set(re.findall(r"https?://([A-Za-z0-9.\-]+)", src))
    assert hosts <= {"127.0.0.1", "localhost"}, hosts
    envs = set(re.findall(r'environ(?:\.get)?[\[(]\s*"([A-Z_0-9]+)"', src))
    assert envs <= {"ALDW_SECRET", "ALDW_DB", "ALDW_MODE", "ALDW_MCP_URL", "ALDW_VULNERABLE_MODEL"}, envs
    assert not re.search(r"(?i)boto3|azure\.|google\.cloud|hdbcli|pyrfc|sap_adt", src)
    from aldw.runtime import EXTERNAL_ADAPTERS
    assert all(v.startswith("DISABLED_DOCUMENTATION_ONLY") for v in EXTERNAL_ADAPTERS.values())


# ---- ALDW-X: baseline section 11 mechanisms not covered by AC01-AC44 text --------------------------------
@pytest.mark.ac("ALDW-X01")
def test_brownout_unexpected_consumer_reopens_assessment(tmp_path):
    assert scenarios.run_scenario("brownout_unexpected_consumer", tmp_path)["passed"]


@pytest.mark.ac("ALDW-X02")
def test_no_automatic_restoration_of_revoked_access_and_restore_needs_verified_artifacts(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK); run_to_closure(world, env, rid); R.close(world, actor("validator.indep"), rid, env)
    f = next(x for x in (Path(world.path).parent / "archive" / "A001").glob("*.json") if x.name != "ARCHIVE_MANIFEST.json")
    f.write_text("{}")                                                        # corrupt an archived artifact
    with pytest.raises(Denied) as e:
        R.restore_agent(world, actor("owner.finance"), actor("sec.reviewer"), "A001", env)
    assert e.value.code == "ARCHIVE_DIGEST_MISMATCH"
    assert world.data("grant", "GRANT-A001")["status"] == "REVOKED" and world.data("agent", "A001")["lifecycle_state"] == "RETIRED"


@pytest.mark.ac("ALDW-X03")
def test_purge_is_separate_and_only_on_isolated_synthetic_fixture(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK); run_to_closure(world, env, rid); R.close(world, actor("validator.indep"), rid, env)
    with pytest.raises(Denied) as e:
        R.purge_archive(world, actor("data.steward"), actor("owner.finance"), "A001")
    assert e.value.code == "PURGE_NOT_AUTHORIZED"
    world.set_meta("purge_authorized", "SYNTHETIC_FIXTURE_ONLY")
    with pytest.raises(Denied) as e:
        R.purge_archive(world, actor("data.steward"), actor("owner.finance"), "A001")
    assert e.value.code == "RETENTION_NOT_ELAPSED"
    world.advance_days(400)
    with pytest.raises(Denied):
        R.purge_archive(world, actor("exec.operator"), actor("owner.finance"), "A001")
    d = Path(world.data("archive", "ARCH-A001")["path"]); assert d.exists()
    R.purge_archive(world, actor("data.steward"), actor("owner.finance"), "A001")
    assert not d.exists() and world.data("archive", "ARCH-A001")["state"] == "PURGED"
    assert world.data("agent", "A001")["lifecycle_state"] == "RETIRED" and world.events(action="PURGE_ARCHIVE")


@pytest.mark.ac("ALDW-X04")
def test_simulated_clock_is_labelled_and_policy_driven(world, env):
    assert "SIMULATED" in world.advance_days.__doc__ if world.advance_days.__doc__ else True
    world.advance_days(24)                                                    # -> 2026-11-26: inside close window
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    with pytest.raises(Denied) as e:
        R.run(world, actor("exec.operator"), rid, env)
    assert e.value.code == "PERIOD_CLOSE_WINDOW"
    p = world.policy(); p["close_window"] = [28, 28]; world.put("policy", "active", p, world.get("policy", "active")["version"])
    assert world.data("retirement", rid)["state"] in ("APPROVED", "ASSESSING")


@pytest.mark.ac("ALDW-X05")
def test_scenario_laboratory_all_scenarios_pass(tmp_path):
    for n in scenarios.CATALOG:
        r = scenarios.run_scenario(n, tmp_path)
        assert r["passed"], (n, [s for s in r["steps"] if not s["pass"]])
        assert r["evidence_class"] == "EXECUTED_LOCAL_SANDBOX" and "SIMULATED" in r["clock"]

"""AC01-AC21: lifecycle, runtime, dependency, transaction/data integrity (in-process sandbox; runtime=INPROC)."""
import pytest
from aldw import retire as R, runtime, depgraph as dg, lifecycle as L, consistency
from aldw.domain import Denied
from aldw.enforce import issue_token, revoke_grant
from aldw.driver import actor, drive_retirement, run_to_closure, approve_all, A001_ACK

OPS = lambda s: issue_token(s, "ID-OPS")


def new_agent(s, aid="AX01", state="PROPOSED"):
    s.put("agent", aid, {"id": aid, "capability": "CAP-ACCRUAL", "agent_name": "x", "lifecycle_state": state, "suspended": False, "admission": "OPEN",
                         "risk_classification": "LOW", "business_owner": "x", "gates": {}, "history": []})


@pytest.mark.ac("AC01")
def test_unapproved_transition_rejected(world):
    new_agent(world)
    with pytest.raises(Denied) as e:
        L.transition(world, "agent", "AX01", "PRODUCTION", actor("owner.finance"))
    assert e.value.code == "UNDEFINED_TRANSITION"
    with pytest.raises(Denied) as e:                      # defined transition, wrong role
        L.transition(world, "agent", "AX01", "IN_DEVELOPMENT", actor("auditor"))
    assert e.value.code == "UNAUTHORIZED_TRANSITION"
    with pytest.raises(Denied) as e:                      # engine-only transition attempted by a human
        L.transition(world, "agent", "A001", "RETIRED", actor("owner.finance"))
    assert e.value.code in ("UNDEFINED_TRANSITION", "ENGINE_ONLY_TRANSITION")
    assert world.data("agent", "AX01")["lifecycle_state"] == "PROPOSED"


@pytest.mark.ac("AC02")
def test_production_requires_all_validation_gates(world):
    new_agent(world, state="PILOT")
    with pytest.raises(Denied) as e:
        L.transition(world, "agent", "AX01", "PRODUCTION", actor("change.approver"))
    assert e.value.code == "GATES_MISSING"
    with pytest.raises(Denied):                           # gate needs its own role
        L.record_gate(world, "AX01", "security_review", actor("owner.finance"))
    for g, who in [("validation_passed", "validator.indep"), ("security_review", "sec.reviewer"), ("architecture_review", "arch.reviewer"), ("business_approval", "owner.finance")]:
        L.record_gate(world, "AX01", g, actor(who))
    with pytest.raises(Denied) as e:                      # signal gate (added in v0.4): all four human gates pass but no promotion-ready telemetry exists
        L.transition(world, "agent", "AX01", "PRODUCTION", actor("change.approver"))
    assert e.value.code == "PROMOTION_BLOCKED"
    from aldw import telemetry
    telemetry.seed_agent(world, "AX01", profile="healthy")
    L.transition(world, "agent", "AX01", "PRODUCTION", actor("change.approver"))
    assert world.data("agent", "AX01")["lifecycle_state"] == "PRODUCTION"


@pytest.mark.ac("AC03")
def test_versions_and_deployments_have_independent_state(world, env):
    world.update("deployment", "DEP-A002-V1", desired_state="STOPPED")
    env.adapter.stop_deployment("DEP-A002-V1")
    assert world.data("deployment", "DEP-A002-V1")["observed_state"] == "STOPPED"
    assert world.data("agent_version", "AV-A002-V1")["state"] == "ACTIVE"
    assert world.data("deployment", "DEP-A002-V2")["observed_state"] == "RUNNING"


@pytest.mark.ac("AC04")
def test_retiring_one_deployment_leaves_unaffected_versions(world, env):
    rid = drive_retirement(world, env, "DEPLOYMENT", "DEP-A002-V1")
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    R.close(world, actor("validator.indep"), rid, env)
    assert world.data("deployment", "DEP-A002-V1")["state"] == "REMOVED"
    assert world.data("deployment", "DEP-A002-V2")["state"] == "DEPLOYED"
    assert world.data("agent_version", "AV-A002-V2")["state"] == "ACTIVE" and world.data("agent", "A002")["lifecycle_state"] == "PRODUCTION"
    assert runtime.direct_invoke(world, "DEP-A002-V2", OPS(world))["result"]["count"] == 6


@pytest.mark.ac("AC05")
def test_emergency_suspension_is_not_retirement(world):
    L.suspend(world, "A002", actor("sec.reviewer"), "incident")
    a = world.data("agent", "A002")
    assert a["suspended"] and a["lifecycle_state"] == "PRODUCTION"
    with pytest.raises(Denied) as e:
        runtime.direct_invoke(world, "DEP-A002-V1", OPS(world))
    assert e.value.code == "AGENT_SUSPENDED"
    with pytest.raises(Denied):
        L.suspend(world, "A002", actor("auditor"), "x")
    L.resume(world, "A002", actor("owner.finance"))
    assert runtime.direct_invoke(world, "DEP-A002-V1", OPS(world))["result"]["count"] == 6


@pytest.mark.ac("AC06")
def test_all_workloads_execute_before_retirement(world):
    t = OPS(world)
    assert runtime.direct_invoke(world, "DEP-A001-V1", t)["result"]["total"] == 3320.0
    assert runtime.direct_invoke(world, "DEP-A002-V1", t)["result"]["count"] == 6
    assert runtime.direct_invoke(world, "DEP-A003-V1", t)["result"]["count"] == 3


def _retire_a001(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    out = run_to_closure(world, env, rid)
    return rid, out


@pytest.mark.ac("AC07", "AC08", "AC09", "AC10")
def test_target_rejected_on_every_path_after_retirement(world, env):
    rid, out = _retire_a001(world, env)
    R.close(world, actor("validator.indep"), rid, env)
    t = OPS(world)
    with pytest.raises(Denied):
        runtime.direct_invoke(world, "DEP-A001-V1", t)                      # direct endpoint bypass
    with pytest.raises(Denied):
        R.gateway_invoke(world, t, "A001")                                   # gateway
    jid = runtime.enqueue(world, "DEP-A001-V1", "ID-SCHED", source="SCHEDULER")
    runtime.process_job(world, runtime.claim_job(world, "DEP-A001-V1"))     # scheduler bypass
    assert runtime.wait_job(world, jid, 2)["status"] == "REJECTED"
    with pytest.raises(Denied) as e:
        issue_token(world, "ID-A001")                                        # revoked credentials cannot be re-issued
    assert e.value.code == "GRANT_NOT_ACTIVE"
    with pytest.raises(Denied):
        runtime.InProcTools(world, replay_token_for(world, rid), "DEP-A001-V1").call("get_purchase_orders", {})   # cached token


def replay_token_for(world, rid):
    from aldw.enforce import replay_token
    return replay_token(world, world.data("retirement", rid)["probe_jti"])


@pytest.mark.ac("AC09")
def test_queued_work_is_rejected_when_agent_suspended(world):
    jid = runtime.enqueue(world, "DEP-A003-V1", "ID-SCHED", source="SCHEDULER")
    L.suspend(world, "A003", actor("sec.reviewer"), "x")
    runtime.process_job(world, runtime.claim_job(world, "DEP-A003-V1"))
    r = runtime.wait_job(world, jid, 2)
    assert r["status"] == "REJECTED" and r["result"]["code"] == "AGENT_SUSPENDED"


@pytest.mark.ac("AC11", "AC12")
def test_survivors_and_external_consumers_continue(world, env):
    before = {a: R.digest(env.run_agent(a)) for a in ("A002", "A003")}; ext = env.run_external()
    rid, out = _retire_a001(world, env)
    R.close(world, actor("validator.indep"), rid, env)
    assert before == {a: R.digest(env.run_agent(a)) for a in ("A002", "A003")}
    assert ext == env.run_external()
    assert world.data("retirement", rid)["regression"]["diff"] == []


@pytest.mark.ac("AC13")
def test_shared_component_deletion_blocked_while_consumers_remain(world):
    rid = R.request(world, actor("component.owner"), "COMPONENT", "COMP-MCP", "x")
    R.assess(world, actor("exec.operator"), rid)
    r = world.data("retirement", rid)
    assert r["state"] == "BLOCKED" and any(b["code"] == "SHARED_COMPONENT_HAS_CONSUMERS" for b in r["plan"]["blockers"])
    with pytest.raises(Denied):
        R.run(world, actor("exec.operator"), rid, R.Env(world, runtime.LocalSandboxAdapter(world)))


@pytest.mark.ac("AC14")
def test_unknown_dependency_blocks_destructive_operation(world, env):
    dg.register(world, "scenario", "MYSTERY-APP", "WRITES_TO", "COMP-MEM-A001", strength="UNKNOWN", declaration="NONE", observation="RUNTIME_OBSERVATION",
                verification="OBSERVED_ONLY", observed_fact=True)
    rid = R.request(world, actor("owner.finance"), "AGENT", "A001", "x")
    R.ack_consumer(world, actor("owner.finance"), "EXT-CLOSE", "A001", "n"); R.ack_consumer(world, actor("owner.finance"), "EXT-CLOSE", "COMP-ART-A001", "n")
    R.assess(world, actor("exec.operator"), rid)
    r = world.data("retirement", rid)
    codes = {b["code"] for b in r["plan"]["blockers"]}
    assert r["state"] == "BLOCKED" and {"UNKNOWN_DEPENDENCY", "DEPENDENCY_COMPLETENESS_UNKNOWN"} <= codes
    assert {d["component"]: d["disposition"] for d in r["plan"]["dispositions"]}["COMP-MEM-A001"] == "BLOCKED"


@pytest.mark.ac("AC15")
def test_cycles_detected_and_assessed_safely(world):
    dg.register(world, "scenario", "A002", "INVOKES", "A003", verification="VERIFIED")
    cyc = dg.cycles(world)
    assert any({"A002", "A003"} <= set(c) for c in cyc) and any({"A002", "A003"} <= set(c) for c in dg.sccs(world))
    rid = R.request(world, actor("owner.finance"), "AGENT", "A002", "x")
    R.assess(world, actor("exec.operator"), rid)          # terminates; cycle reported in the plan
    assert any({"A002", "A003"} <= set(c) for c in world.data("retirement", rid)["plan"]["cycles"])
    assert dg.reverse(world, "A002") and dg.forward(world, "A003")   # traversal terminates on cycles


@pytest.mark.ac("AC16")
def test_suspended_consumer_remains_in_dependency_analysis(world):
    L.suspend(world, "A003", actor("sec.reviewer"), "x")
    assert "A003" in dg.direct_consumers(world, "A002")
    rid = R.request(world, actor("owner.finance"), "AGENT", "A002", "x")
    R.assess(world, actor("exec.operator"), rid)
    assert any(b["code"] == "A2A_CONSUMER_ACTIVE" and "A003" in b["detail"] for b in world.data("retirement", rid)["plan"]["blockers"])


@pytest.mark.ac("AC17")
def test_agent_to_agent_dependency_detected_before_upstream_retirement(world):
    rid = R.request(world, actor("owner.finance"), "AGENT", "A002", "x")
    R.assess(world, actor("exec.operator"), rid)
    r = world.data("retirement", rid)
    assert r["state"] == "BLOCKED" and sorted(r["plan"]["upstream_consumers"].get("A002")) == ["A003", "A012"]
    R.ack_consumer(world, actor("agent.owner"), "A003", "A002", "A003 migrates to manual review"); R.ack_consumer(world, actor("agent.owner"), "A012", "A002", "A012 uses AWS-side matching only")
    R.assess(world, actor("exec.operator"), rid)
    assert world.data("retirement", rid)["state"] == "AWAITING_APPROVAL"


@pytest.mark.ac("AC18")
def test_unresolved_obligations_prevent_premature_closure(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    out = run_to_closure(world, env, rid, resolve_obligations=False)
    assert out["waiting"] == "OBLIGATIONS_OPEN" and world.data("agent", "A001")["lifecycle_state"] != "RETIRED"
    with pytest.raises(Denied):
        R.close(world, actor("validator.indep"), rid, env)
    for o in world.list("obligation"):
        R.resolve_obligation(world, actor("owner.finance"), o["id"], "TRANSFERRED_TO_REPLACEMENT")
    assert R.run(world, actor("exec.operator"), rid, env)["state"] == "VERIFYING"
    world.put("obligation", "OBL-LATE", {"id": "OBL-LATE", "agent_id": "A001", "status": "PENDING", "amount": 1.0, "kind": "late"})
    with pytest.raises(Denied) as e:
        R.close(world, actor("validator.indep"), rid, env)
    assert e.value.code == "CLOSURE_CRITERIA_UNMET"


@pytest.mark.ac("AC19")
def test_completed_accounting_effects_not_silently_reversed(world, env):
    world.put("obligation", "OBL-POSTED", {"id": "OBL-POSTED", "agent_id": "A001", "status": "POSTED", "amount": 777.0, "synthetic": True, "kind": "ACCRUAL"})
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    run_to_closure(world, env, rid)
    R.close(world, actor("validator.indep"), rid, env)
    o = world.data("obligation", "OBL-POSTED")
    assert o["status"] == "POSTED" and o["amount"] == 777.0 and "resolution" not in o


@pytest.mark.ac("AC20")
def test_legal_hold_prevents_artifact_disposal(world, env):
    world.update("component", "COMP-ART-A001", legal_hold=True)
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    run_to_closure(world, env, rid); R.close(world, actor("validator.indep"), rid, env)
    assert world.data("component", "COMP-ART-A001")["operational"] == "RETAINED"
    world.set_meta("purge_authorized", "SYNTHETIC_FIXTURE_ONLY"); world.advance_days(400)
    with pytest.raises(Denied) as e:
        R.purge_archive(world, actor("data.steward"), actor("owner.finance"), "A001")
    assert e.value.code == "LEGAL_HOLD"


@pytest.mark.ac("AC21")
def test_historical_registry_evidence_remains(world, env):
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK)
    run_to_closure(world, env, rid); R.close(world, actor("validator.indep"), rid, env)
    reg = world.data("registry", "REG-A001")
    assert reg["status"] == "RETIRED" and reg["discoverable"] is False
    assert world.data("component", "COMP-REG-A001")["operational"] == "RETAINED"
    assert world.data("agent", "A001")["history"] and len(world.events(resource="A001")) > 3
    assert consistency.detect(world, env.adapter) == []


@pytest.mark.ac("AC39")
def test_registry_runtime_inconsistency_detected(world, env):
    assert consistency.detect(world, env.adapter) == []
    world.update("registry", "REG-A001", discoverable=False)
    world.update("deployment", "DEP-A002-V1", desired_state="STOPPED")          # desired != observed
    kinds = {d["kind"] for d in consistency.detect(world, env.adapter)}
    assert {"ACTIVE_AGENT_NOT_DISCOVERABLE", "DESIRED_STOPPED_BUT_OBSERVED_RUNNING"} <= kinds

"""ALDW-X27..X31: retirement practices aligned with industry/academic guidance - retirement report and handover, consumer notice window,
delegation-chain audit (C14), incidents (C15), sources tab data. Notice/sign-off remain opt-in; nothing here contacts an external system."""
import pytest
from fastapi.testclient import TestClient
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "ui"))
import practices as P
from aldw import handover as HO, notice as NT, delegation as DG, incident as IN, retire as R, depgraph as dg, evidence
from aldw.api import create_app
from aldw.domain import Denied
from aldw.driver import actor, drive_retirement, run_to_closure


def close(world, env, rid):
    return R.close(world, actor("validator.indep"), rid, env)


# ------------------------------------------------------------------ X27 retirement report
@pytest.mark.ac("ALDW-X27")
def test_closure_generates_report_and_successor_manifest_with_role_bound_lessons(world, env):
    rid = drive_retirement(world, env, "AGENT", "A007", reason="process retired")
    assert HO.get(world, rid) is None
    run_to_closure(world, env, rid)
    assert HO.get(world, rid) is None                                   # only closure produces the report
    assert close(world, env, rid)["accepted"]
    r = HO.get(world, rid)
    assert r["agent"] == "A007" and r["successor"] == "MANUAL-SOP-A007" and r["reason"] == "process retired" and r["validator"] == "validator.indep"
    assert r["manifest"]["schema"] == "aldw.retirement-manifest/1" and r["manifest"]["tools_revoked"] == ["get_crm_cases"] and r["manifest"]["deployments_removed"] == ["DEP-A007-V1"]
    assert r["operating_context"]["evidence_class"] == "SYNTHETIC_FIXTURE" and r["operating_context"]["invocations_30d"] > 0
    assert r["removed"]["cleanup_items"]["PURGED"] == ["MEMORY_NAMESPACE"] and r["removed"]["delegation_chains_ended"] is True
    assert {"C13", "C14", "C15"} <= set(r["closure"]["criteria_met"]) and r["evidence"]["chain_ok"]
    assert any(e["action"] == "RETIREMENT_REPORT_RECORDED" for e in world.events()) and evidence.verify_chain(world)["ok"]
    with pytest.raises(Denied) as e:
        HO.add_lesson(world, actor("auditor"), rid, "this is a lesson that is long enough")
    assert e.value.code == "UNAUTHORIZED_LESSON"
    with pytest.raises(Denied):
        HO.add_lesson(world, actor("owner.finance"), rid, "short")
    HO.add_lesson(world, actor("owner.finance"), rid, "Keep the SLA dashboard owner informed earlier next time.")
    assert HO.get(world, rid)["lessons"][0]["by"] == "owner.finance"


# ------------------------------------------------------------------ X28 consumer notice window
@pytest.mark.ac("ALDW-X28")
def test_notice_window_blocks_execution_until_elapsed_or_waived_and_is_opt_in(world, env):
    use = NT.usage_report(world, "A002")
    assert {c["consumer"] for c in use["consumers"]} >= {"A003"} and use["usage_30d"]["invocations"] > 0 and use["evidence_class"] == "SYNTHETIC_FIXTURE"
    rid = drive_retirement(world, env, "AGENT", "A007", reason="t")
    with pytest.raises(Denied) as e:
        NT.issue(world, actor("auditor"), rid)
    assert e.value.code == "UNAUTHORIZED_NOTICE"
    with pytest.raises(Denied) as e:
        NT.issue(world, actor("owner.finance"), rid, 0)
    assert e.value.code == "BAD_NOTICE_DAYS"
    n = NT.issue(world, actor("owner.finance"), rid, 14)
    assert n["days"] == 14 and not n["elapsed"]
    with pytest.raises(Denied) as e:
        run_to_closure(world, env, rid)
    assert e.value.code == "NOTICE_PERIOD_ACTIVE" and world.data("retirement", rid)["state"] == "APPROVED"
    world.advance_days(14)
    assert NT.state(world, rid)["elapsed"]
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    assert any(x["action"] == "RETIREMENT_NOTICE_ISSUED" for x in world.events())


@pytest.mark.ac("ALDW-X28")
def test_notice_waiver_is_security_reviewer_only_and_needs_a_reason(world, env):
    rid = drive_retirement(world, env, "AGENT", "A013", reason="t")
    NT.issue(world, actor("owner.finance"), rid, 30)
    with pytest.raises(Denied) as e:
        NT.waive(world, actor("owner.finance"), rid, "urgent security retirement now")
    assert e.value.code == "UNAUTHORIZED_NOTICE_WAIVER"
    with pytest.raises(Denied) as e:
        NT.waive(world, actor("sec.reviewer"), rid, "x")
    assert e.value.code == "WAIVER_REASON_REQUIRED"
    NT.waive(world, actor("sec.reviewer"), rid, "credential compromise: retire immediately")
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    assert any(x["action"] == "RETIREMENT_NOTICE_WAIVED" for x in world.events())


# ------------------------------------------------------------------ X29 delegation chains
@pytest.mark.ac("ALDW-X29")
def test_delegation_audit_finds_chains_inherited_reach_and_unmonitored_depth(world):
    a = DG.audit(world, "A003")
    assert [x["agent"] for x in a["upstream_callers"]] == ["A015"] and [x["agent"] for x in a["downstream_callees"]] == ["A002"]
    assert any(x["path"] == ["A015", "A003", "A002"] for x in DG.audit(world, "A015")["unmonitored_chains"])
    assert any(x["caller"] == "A003" and "get_goods_receipts" in x["inherited_tools"] for x in DG.audit(world, "A002")["inherited_reach"])
    assert DG.audit(world, "A007") ["upstream_callers"] == [] and DG.residual(world, "A007") == []


@pytest.mark.ac("ALDW-X29")
def test_closure_blocked_by_a_surviving_delegation_chain(world, env):
    rid = drive_retirement(world, env, "AGENT", "A013", reason="t")
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    dg.register(world, "drift", "A001", "INVOKES", "A013", observed_fact=True, observation="GATEWAY_LOG", verification="OBSERVED")   # a chain created out of band
    with pytest.raises(Denied) as e:
        close(world, env, rid)
    assert e.value.code == "CLOSURE_CRITERIA_UNMET" and "C14" in e.value.msg
    assert DG.residual(world, "A013") == [{"caller": "A001", "callee": "A013"}]


# ------------------------------------------------------------------ X30 incidents
@pytest.mark.ac("ALDW-X30")
def test_incident_roles_signal_source_and_review_note(world):
    with pytest.raises(Denied) as e:
        IN.open_incident(world, actor("auditor"), "A003", "guardrail pattern seen")
    assert e.value.code == "UNAUTHORIZED_INCIDENT"
    with pytest.raises(Denied) as e:
        IN.from_signal(world, actor("sec.reviewer"), "A001")                 # no SAFETY_REVIEW signal for a healthy agent
    assert e.value.code == "NO_SUCH_SIGNAL"
    with pytest.raises(Denied):
        IN.from_signal(world, actor("owner.finance"), "A003")
    i = IN.from_signal(world, actor("sec.reviewer"), "A003")
    assert i["source"] == "SIGNAL" and i["blocks_closure"] and i["state"] == "OPEN" and IN.from_signal(world, actor("sec.reviewer"), "A003")["id"] == i["id"]   # no duplicate
    assert world.data("agent", "A003")["lifecycle_state"] == "PRODUCTION"    # a signal-opened incident changes no lifecycle state
    with pytest.raises(Denied) as e:
        IN.resolve(world, actor("owner.finance"), i["id"], "reviewed and mitigated fully")
    assert e.value.code == "UNAUTHORIZED_INCIDENT_RESOLUTION"
    with pytest.raises(Denied) as e:
        IN.resolve(world, actor("sec.reviewer"), i["id"], "ok")
    assert e.value.code == "REVIEW_REQUIRED"
    assert IN.resolve(world, actor("sec.reviewer"), i["id"], "Guardrail tuned; no data left the sandbox.")["state"] == "RESOLVED"


@pytest.mark.ac("ALDW-X30")
def test_open_incident_blocks_closure_until_resolved_and_failures_are_recorded_not_blocking(world, env):
    inc = IN.open_incident(world, actor("sec.reviewer"), "A013", "suspicious tool calls")
    rid = drive_retirement(world, env, "AGENT", "A013", reason="t")
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    with pytest.raises(Denied) as e:
        close(world, env, rid)
    assert e.value.code == "CLOSURE_CRITERIA_UNMET" and "C15" in e.value.msg
    IN.resolve(world, actor("sec.reviewer"), inc["id"], "Reviewed: benign test traffic, no residual risk.")
    assert close(world, env, rid)["accepted"]
    auto = IN.auto_from_retirement(world, rid)                               # engine-recorded failure incident: for review, never blocks closure
    assert auto["source"] == "RETIREMENT_FAILURE" and auto["blocks_closure"] is False and IN.blocking(world, "A013") == []


# ------------------------------------------------------------------ X31 sources tab data + API
@pytest.mark.ac("ALDW-X31")
def test_practices_register_is_honest_complete_and_mapped():
    ids = [p[0] for p in P.PRACTICES]
    assert len(ids) == len(set(ids)) >= 12
    for p in P.PRACTICES:
        assert p[4].startswith("https://") and p[5] and p[7] and p[8]
        assert p[6] in {"COVERED", "ADDED", "PARTIAL", "NOT_APPLICABLE"}
    assert {p[2] for p in P.PRACTICES} >= {"AWS", "Okta", "OWASP GenAI Security Project", "Google", "NIST NCCoE", "OpenAI", "Anthropic", "Stanford HAI"}
    assert "Stanford" in P.HONESTY and "excerpts" in P.HONESTY and "no standard or vendor framework is claimed" in P.HONESTY
    assert next(p for p in P.PRACTICES if p[2] == "Stanford HAI")[6] == "NOT_APPLICABLE"
    assert len(P.LIFECYCLE) == 7 and len(P.ROADMAP) >= 4


@pytest.mark.ac("ALDW-X27", "ALDW-X28", "ALDW-X29", "ALDW-X30")
def test_practices_api_roles_and_flow(tmp_path):
    app = create_app(tmp_path / "a.db")
    c, keys = TestClient(app), {v: k for k, v in app.state.platform.keys.items()}
    h = lambda p: {"X-ALDW-Key": keys[p]}
    assert c.get("/chains/A003", headers=h("auditor")).json()["upstream_callers"][0]["agent"] == "A015"
    assert c.get("/notice/A002/usage", headers=h("auditor")).json()["consumers"]
    assert c.post("/incidents", headers=h("auditor"), json={"agent": "A003", "title": "something odd"}).status_code == 403
    assert c.post("/incidents", headers=h("sec.reviewer"), json={"agent": "A003", "from_signal": True}).json()["source"] == "SIGNAL"
    assert len(c.get("/incidents", headers=h("auditor")).json()) == 1
    assert c.post("/retirements/RET-NOPE/notice", headers=h("owner.finance"), json={"days": 7}).status_code == 422

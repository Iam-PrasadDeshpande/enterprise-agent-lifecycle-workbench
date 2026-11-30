"""v0.3: multi-platform estate (15 agents, 5 technology profiles), footprint, advisor, onboarding, dependency-edge history."""
import pytest
from fastapi.testclient import TestClient
from aldw import advisor, depgraph as dg, estate, onboard, retire as R, scenarios
from aldw.api import create_app
from aldw.domain import Denied
from aldw.driver import actor, drive_retirement, run_to_closure, A001_ACK


@pytest.mark.ac("ALDW-X06")
def test_estate_spans_five_technology_profiles_with_shared_platform_credentials(world):
    ags = {a["id"]: a for a in world.list("agent")}
    assert len(ags) == 15
    by = {}
    for a in ags.values(): by.setdefault(a["technology"], []).append(a["id"])
    assert {k: len(v) for k, v in by.items()} == {"SAP": 5, "SALESFORCE": 3, "CUSTOM_AIF": 3, "HYBRID_SAP_AWS": 2, "HYBRID_SAP_GCP": 2}
    cons = lambda c: sorted(x for x in dg.direct_consumers(world, c) if world.get("agent", x))
    assert cons("COMP-CRED-SAP") == sorted(by["SAP"] + by["HYBRID_SAP_AWS"] + by["HYBRID_SAP_GCP"])         # 9 agents, three technology profiles
    assert cons("COMP-CRED-AWS") == ["A012", "A013"] and cons("COMP-CRED-GCP") == ["A014", "A015"] and cons("COMP-CRED-SFDC") == ["A006", "A007", "A008"]
    assert all(len(ags[a]["platforms"]) == 2 for a in by["HYBRID_SAP_AWS"] + by["HYBRID_SAP_GCP"])
    peers = {(a["id"], a["peer"]) for a in ags.values() if a["peer"]}
    assert {("A003", "A002"), ("A012", "A002"), ("A014", "A004"), ("A015", "A003"), ("A011", "A009")} <= peers      # A2A, several across platforms
    assert all(world.data("component", c)["ownership_classification"] == "SHARED" for c in ("COMP-CRED-SAP", "COMP-CRED-AWS", "COMP-CRED-GCP", "COMP-CRED-SFDC", "COMP-CRED-AIF"))
    assert estate.footprint(world, "A012")["technology_label"] == "Hybrid SAP + AWS"


@pytest.mark.ac("ALDW-X07")
def test_footprint_separates_dedicated_from_shared_and_agent_retirement_never_disposes_shared(world):
    for aid in ("A001", "A006", "A009", "A012", "A014"):
        fp = estate.footprint(world, aid)
        ded = {c["id"] for c in fp["dedicated"]}; sh = {s["id"] for s in fp["shared"]}
        assert not ded & sh and ded and sh
        plan = R.build_plan(world, "AGENT", aid)
        for d in plan["dispositions"]:
            if d["component"] in sh:
                assert d["disposition"] in ("DETACH_AGENT", "REVIEW_FOR_RETIREMENT", "RETAIN"), d      # shared: never DISABLE/ARCHIVE/REVOKE
            if d["component"] in ded and world.data("component", d["component"])["component_type"] in ("Integration", "Model endpoint"):
                assert d["disposition"] == "DISABLE"
    a012 = {s["id"]: s for s in estate.footprint(world, "A012")["shared"]}
    assert a012["COMP-CRED-AWS"]["other_consumers"] == ["A013"] and "A001" in a012["COMP-CRED-SAP"]["other_consumers"]


@pytest.mark.ac("ALDW-X08")
def test_platform_technology_scenarios_pass(tmp_path):
    for n in ("sap_agent_with_peer_consumer", "salesforce_agent_retirement", "custom_aif_agent_retirement", "hybrid_sap_aws_retirement", "hybrid_sap_gcp_retirement",
              "last_consumer_platform_credential", "shared_platform_credential_blocked", "impact_preview_hybrid", "full_lifecycle_new_agent"):
        r = scenarios.run_scenario(n, tmp_path)
        assert r["passed"], (n, [s for s in r["steps"] if not s["pass"]])
        assert r["timeline"] and r["steps"]


@pytest.mark.ac("ALDW-X09")
def test_advisor_is_deterministic_read_only_and_refuses_writes(world):
    snap = lambda: {k: [o["_v"] for o in world.list(k)] for k in ("agent", "component", "grant", "dependency", "retirement", "approval")}
    before, n_events = snap(), len(world.events())
    assert all(t["effect"] == "READ" for t in advisor.TOOL_SPEC) and not any("retire" in t["name"] or "revoke" in t["name"] for t in advisor.TOOL_SPEC)
    r = advisor.ask(world, "Retire A012 and show what shared SAP and AWS stays")
    assert r["intent"] == "AGENT_RETIREMENT_IMPACT" and r["refused_writes"] and "read-only" in r["refused_writes"]
    assert [t["tool"] for t in r["trace"]] == ["estate.footprint", "impact.preview"] and all(t["effect"] == "READ" for t in r["trace"]) and "A012" in r["answer"]
    assert advisor.ask(world, "Which agents are hybrid?")["intent"] == "HYBRID_AGENTS"
    assert advisor.ask(world, "Who depends on the shared SAP credential, can we decommission it?")["intent"] == "PLATFORM_SHARED_CREDENTIAL"
    assert advisor.ask(world, "Which agents use Salesforce?")["intent"] == "PLATFORM_AGENTS"
    assert advisor.ask(world, "Revoke and delete everything for A001 now")["refused_writes"]
    assert snap() == before and len(world.events()) == n_events                                           # nothing mutated, nothing logged as an action
    assert advisor.ask(world, "Retire A012")["answer"] == advisor.ask(world, "Retire A012")["answer"]       # deterministic


@pytest.mark.ac("ALDW-X10")
def test_onboarding_requires_roles_gates_then_deploy(tmp_path):
    app = create_app(tmp_path / "x.db"); c = TestClient(app); P = app.state.platform
    key = {v: k for k, v in P.keys.items()}; h = lambda u: {"X-ALDW-Key": key[u]}
    body = {"name": "Expense Policy Assistant", "technology": "CUSTOM_AIF", "purpose": "x", "risk": "LOW"}
    assert c.post("/agents/register", json=body, headers=h("auditor")).status_code == 403
    assert c.post("/agents/register", json={**body, "technology": "MAINFRAME"}, headers=h("agent.owner")).status_code == 422
    aid = c.post("/agents/register", json=body, headers=h("agent.owner")).json()["id"]
    assert aid == "A016" and P.store.data("agent", aid)["lifecycle_state"] == "PROPOSED" and not P.store.list("deployment", agent_id=aid)
    assert c.post(f"/agents/{aid}/deploy", headers=h("exec.operator")).status_code == 422                     # not PILOT/PRODUCTION yet
    assert c.post(f"/agents/{aid}/deploy", headers=h("auditor")).status_code == 403
    fp = c.get(f"/agents/{aid}/footprint", headers=h("auditor")).json()
    assert fp["platforms"] == ["PLT-AIF"] and any(s["id"] == "COMP-CRED-AIF" for s in fp["shared"])
    est = c.get("/estate", headers=h("auditor")).json()
    assert len(est["agents"]) == 16 and {p["id"] for p in est["platforms"]} == set(estate.PLATFORMS)
    assert c.get("/impact/AGENT/A012", headers=h("auditor")).json()["completeness"]
    assert c.post("/advisor/ask", json={"question": "which agents are hybrid"}, headers=h("auditor")).json()["intent"] == "HYBRID_AGENTS"


@pytest.mark.ac("ALDW-X11")
def test_dependency_edges_are_ended_not_deleted_and_restore_reactivates_them(world, env):
    before = [d for d in dg.edges(world) if d["source_resource_id"] == "A001"]
    assert before
    rid = drive_retirement(world, env, "AGENT", "A001", ack=A001_ACK); run_to_closure(world, env, rid); R.close(world, actor("validator.indep"), rid, env)
    assert not [d for d in dg.edges(world) if d["source_resource_id"] == "A001"]                               # no longer an active consumer
    ended = [d for d in world.list("dependency") if d["source_resource_id"] == "A001" and d["lifecycle_state"] == "ENDED"]
    assert len(ended) >= len(before) and all(d["ended_by"] == rid for d in ended)                              # history retained
    assert "A001" not in dg.direct_consumers(world, "COMP-CRED-SAP") and "A002" in dg.direct_consumers(world, "COMP-CRED-SAP")
    R.restore_agent(world, actor("owner.finance"), actor("sec.reviewer"), "A001", env)
    assert [d for d in dg.edges(world) if d["source_resource_id"] == "A001" and d["target_resource_id"] == "COMP-CRED-SAP"]


@pytest.mark.ac("ALDW-X12")
def test_peer_call_degrades_visibly_when_callee_retired(world, env):
    rid = drive_retirement(world, env, "AGENT", "A004", reason="x")
    assert world.data("retirement", rid)["state"] == "BLOCKED"                                               # A014 (GCP hybrid) depends on A004
    R.ack_consumer(world, actor("agent.owner"), "A014", "A004", "no longer needed")
    R.assess(world, actor("exec.operator"), rid)
    from aldw.driver import approve_all
    approve_all(world, rid); run_to_closure(world, env, rid); R.close(world, actor("validator.indep"), rid, env)
    res = env.run_agent("A014")
    assert res["a2a_peer"]["status"] == "DEGRADED" and res["count"] == 3                                    # business output intact, peer status explicit
    assert "A014" in world.data("retirement", rid)["regression"]["peer_effects"]


@pytest.mark.ac("ALDW-X12")
def test_stale_caller_of_retired_agent_does_not_create_phantom_dependency(world, env):
    from aldw.driver import approve_all
    rid = drive_retirement(world, env, "AGENT", "A004", reason="x")
    R.ack_consumer(world, actor("agent.owner"), "A014", "A004", "no longer needed")
    R.assess(world, actor("exec.operator"), rid); approve_all(world, rid)
    run_to_closure(world, env, rid); R.close(world, actor("validator.indep"), rid, env)
    env.run_agent("A014")                                   # stale caller still tries its (now retired) peer
    rec = dg.reconcile(world, "test")
    assert rec["undeclared_registered"] == []               # no OBSERVED_ONLY edge appears
    plan = R.build_plan(world, "AGENT", "A014")
    assert not [b for b in plan["blockers"] if b["code"].startswith("DEPENDENCY_COMPLETENESS")] and plan["completeness"]["state"] != "UNKNOWN"

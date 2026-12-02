"""ALDW-X14..X18: cross-platform identity lifecycle and orphaned permissions (synthetic SAP + Microsoft Entra ledger; revocation is SIMULATED)."""
import pytest
from fastapi.testclient import TestClient
from aldw import identity as ID, retire as R, runtime, scenarios
from aldw.api import create_app
from aldw.domain import Denied
from aldw.driver import actor, drive_retirement, run_to_closure
from aldw.enforce import issue_token

FC, DEP = ID.person_id("Finance Controller"), ID.person_id("Deputy Finance Controller")


def retire_to_verifying(world, env, agent="A012", signoff=False):
    rid = drive_retirement(world, env, "AGENT", agent, reason="t")
    if signoff:
        ID.require_signoff(world, actor("owner.finance"), rid)
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    return rid


@pytest.mark.ac("ALDW-X14")
def test_owner_leaving_reassigns_and_recertifies_without_retiring(world, env):
    ops = issue_token(world, "ID-OPS")
    out = ID.owner_event(world, actor("owner.finance"), FC, "LEFT")
    assert out["retirement_triggered"] is False and "A012" in out["agents_needing_new_owner"] and "A006" not in out["agents_needing_new_owner"]
    assert world.list("retirement") == []
    ag = world.data("agent", "A012")
    assert (ag["lifecycle_state"], ag["suspended"]) == ("PRODUCTION", False)
    assert runtime.direct_invoke(world, "DEP-A012-V1", ops)["result"]["count"] >= 1          # keeps running while recertification is open
    assert world.data("entitlement", "ENT-A012-DELEG")["flag"] == "DELEGATION_OF_DEPARTED_OWNER"
    with pytest.raises(Denied) as e:
        ID.recertify(world, actor("sec.reviewer"), "A012", {})
    assert e.value.code == "OWNER_NOT_ACTIVE"
    ID.reassign_owner(world, actor("owner.finance"), "A012", DEP)
    keep = {i: "KEEP" for i in world.data("recert", "RECERT-A012")["items"]}
    with pytest.raises(Denied) as e:
        ID.recertify(world, actor("sec.reviewer"), "A012", keep)                            # a departed owner's delegation cannot be waved through
    assert e.value.code == "DELEGATION_NOT_KEPT"
    with pytest.raises(Denied) as e:
        ID.recertify(world, actor("owner.finance"), "A012", keep)
    assert e.value.code == "UNAUTHORIZED_RECERT"
    ID.recertify(world, actor("sec.reviewer"), "A012", {**keep, "ENT-A012-DELEG": "REISSUE"})
    assert world.data("owner_assignment", "A012")["status"] == "CERTIFIED" and world.data("agent", "A012")["business_owner"] == "Deputy Finance Controller"
    assert world.data("entitlement", "ENT-A012-DELEG")["status"] == "REVOKED" and world.data("entitlement", "ENT-A012-DELEG-R")["status"] == "ACTIVE"
    assert world.data("agent", "A012")["lifecycle_state"] == "PRODUCTION"
    assert {"OWNER_LEFT", "OWNER_REASSIGNED", "ACCESS_RECERTIFIED"} <= {x["action"] for x in world.events()}


@pytest.mark.ac("ALDW-X14")
def test_owner_role_change_only_flags_delegation_for_review(world):
    ID.owner_event(world, actor("owner.finance"), FC, "ROLE_CHANGED")
    assert world.data("entitlement", "ENT-A001-DELEG")["flag"] == "DELEGATION_OWNER_ROLE_CHANGED"
    assert world.data("agent", "A001")["lifecycle_state"] == "PRODUCTION"
    with pytest.raises(Denied):
        ID.owner_event(world, actor("auditor"), FC, "LEFT")


@pytest.mark.ac("ALDW-X15")
def test_retirement_revokes_sap_entra_delegated_credential_and_mcp_access_and_rejects_use(world, env):
    before = {e["id"]: e["status"] for e in world.list("entitlement", agent_id="A012")}
    assert {"SAP_ROLE", "SAP_TECH_USER", "ENTRA_SERVICE_PRINCIPAL", "ENTRA_CLIENT_SECRET", "ENTRA_DELEGATED_CONSENT", "MCP_TOOL_GRANT"} <= {e["type"] for e in world.list("entitlement", agent_id="A012")}
    assert set(before.values()) == {"ACTIVE"}
    rid = retire_to_verifying(world, env)
    assert all(e["status"] == "REVOKED" and e["execution"] == "SIMULATED_REVOCATION" for e in world.list("entitlement", agent_id="A012"))
    probes = [v for v in world.data("retirement", rid)["verification"] if v["path"].split(":")[0] in ("SAP", "ENTRA", "MCP", "OTHER")]
    assert {"SAP", "ENTRA", "MCP"} <= {p["path"].split(":")[0] for p in probes} and all(p["pass"] and p["observed"] != "ALLOWED" for p in probes)
    for e in world.list("entitlement", agent_id="A012"):
        with pytest.raises(Denied):
            ID.attempt_access(world, e["id"])
    d11 = next(x for x in R.steps_status(world, rid) if x["step"] == "D11")["result"]
    assert d11["identity"]["execution"] == "SIMULATED_REVOCATION" and "no SAP system" in d11["identity"]["note"]


@pytest.mark.ac("ALDW-X16")
def test_shared_identities_are_detached_not_revoked_and_survivors_keep_working(world, env):
    sap_users = world.data("entitlement", "ENT-SHARED-SAP-COMM")["consumers"]
    assert "A012" in sap_users and len(sap_users) > 1
    plan_fx = {x["id"]: x["effect"] for x in ID.preview(world, "A012")}
    assert plan_fx["ENT-SHARED-SAP-COMM"].startswith("RETAIN") and plan_fx["ENT-A012-SAPROLE"].startswith("REVOKE")
    rid = retire_to_verifying(world, env)
    for sid in ("ENT-SHARED-SAP-COMM", "ENT-SHARED-ENTRA-APPROLE", "ENT-SHARED-ENTRA-GROUP"):
        e = world.data("entitlement", sid)
        assert e["status"] == "ACTIVE" and "A012" not in e["consumers"] and e["consumers"]
        assert ID.attempt_access(world, sid)["accepted"]
    assert world.data("entitlement", "ENT-A013-SAPROLE")["status"] == "ACTIVE"
    assert [c for c in R.close(world, actor("validator.indep"), rid, env)["criteria"] if c["id"] == "C11"][0]["met"]


@pytest.mark.ac("ALDW-X16")
def test_last_consumer_of_a_shared_identity_is_kept_and_flagged_for_review(world, env):
    world.update("entitlement", "ENT-SHARED-ENTRA-GROUP", consumers=["A012"])
    retire_to_verifying(world, env)
    g = world.data("entitlement", "ENT-SHARED-ENTRA-GROUP")
    assert g["status"] == "ACTIVE" and g["consumers"] == [] and g["flag"] == "LAST_CONSUMER_REVIEW_FOR_RETIREMENT"


@pytest.mark.ac("ALDW-X17")
def test_residual_access_blocks_closure_until_revoked_by_security_reviewer(world, env):
    ID.inject_residual(world, actor("sec.reviewer"), "A012")
    rid = retire_to_verifying(world, env)
    assert world.data("entitlement", "ENT-A012-SHADOW")["status"] == "ACTIVE"             # undeclared access was NOT silently revoked
    with pytest.raises(Denied) as e:
        R.close(world, actor("validator.indep"), rid, env)
    assert e.value.code == "CLOSURE_CRITERIA_UNMET" and "C10" in e.value.msg
    assert world.data("agent", "A012")["lifecycle_state"] == "RETIREMENT_IN_PROGRESS"
    assert [x["id"] for x in ID.scan_residual(world, "A012")] == ["ENT-A012-SHADOW"]
    with pytest.raises(Denied) as e:
        ID.resolve_orphan(world, actor("validator.indep"), "ENT-A012-SHADOW")
    assert e.value.code == "UNAUTHORIZED_ORPHAN_RESOLUTION"
    with pytest.raises(Denied) as e:
        ID.resolve_orphan(world, actor("sec.reviewer"), "ENT-A012-SHADOW", "ACCEPT")
    assert e.value.code == "RESOLUTION_NOT_ALLOWED"
    ID.resolve_orphan(world, actor("sec.reviewer"), "ENT-A012-SHADOW")
    with pytest.raises(Denied):
        ID.attempt_access(world, "ENT-A012-SHADOW")
    assert R.close(world, actor("validator.indep"), rid, env)["accepted"] is True
    assert world.data("agent", "A012")["lifecycle_state"] == "RETIRED"


@pytest.mark.ac("ALDW-X18")
def test_joint_it_business_signoff_is_required_when_opened_and_role_bound(world, env):
    rid = retire_to_verifying(world, env, signoff=True)
    with pytest.raises(Denied) as e:
        R.close(world, actor("validator.indep"), rid, env)
    assert e.value.code == "CLOSURE_CRITERIA_UNMET" and "C12" in e.value.msg
    with pytest.raises(Denied) as e:
        ID.sign(world, actor("owner.finance"), rid, "IT")
    assert e.value.code == "UNAUTHORIZED_SIGNOFF"
    with pytest.raises(Denied) as e:
        ID.sign(world, actor("sec.reviewer"), rid, "BUSINESS")
    assert e.value.code == "UNAUTHORIZED_SIGNOFF"
    ID.sign(world, actor("owner.finance"), rid, "BUSINESS")
    with pytest.raises(Denied):                                                              # one side alone is not joint sign-off
        R.close(world, actor("validator.indep"), rid, env)
    ID.sign(world, actor("sec.reviewer"), rid, "IT")
    assert R.close(world, actor("validator.indep"), rid, env)["accepted"]
    assert {"SIGNOFF_BUSINESS", "SIGNOFF_IT", "CLOSURE_ACCEPTED"} <= {x["action"] for x in world.events()}


@pytest.mark.ac("ALDW-X18")
def test_signoff_refused_before_verification_and_standard_retirements_unaffected(world, env):
    rid = drive_retirement(world, env, "AGENT", "A006", reason="t")
    ID.require_signoff(world, actor("owner.finance"), rid)
    with pytest.raises(Denied) as e:
        ID.sign(world, actor("sec.reviewer"), rid, "IT")
    assert e.value.code == "NOT_VERIFYING"
    rid2 = drive_retirement(world, env, "AGENT", "A007", reason="t")                         # no sign-off opened -> standard behaviour preserved
    run_to_closure(world, env, rid2)
    assert R.close(world, actor("validator.indep"), rid2, env)["accepted"]


@pytest.mark.ac("ALDW-X14", "ALDW-X15", "ALDW-X16", "ALDW-X17", "ALDW-X18")
def test_dedicated_scenario_passes_with_before_after_views(tmp_path):
    r = scenarios.run_scenario("cross_platform_identity_lifecycle", tmp_path)
    assert r["passed"], [s for s in r["steps"] if not s["pass"]]
    assert len(r["steps"]) >= 35 and r["evidence_class"] == "EXECUTED_LOCAL_SANDBOX"
    v = r["views"]
    assert list(v) == ["1_before_owner_change", "2_after_recertification", "3_after_revocation_before_closure", "4_after_closure"]
    assert {x["status"] for x in v["1_before_owner_change"] if x["scope"] == "AGENT_SPECIFIC"} == {"ACTIVE"}
    assert {x["status"] for x in v["4_after_closure"] if x["scope"] == "AGENT_SPECIFIC"} == {"REVOKED"}
    assert {x["status"] for x in v["4_after_closure"] if x["scope"] == "SHARED"} == {"DETACHED"}                 # A012 no longer uses them; they stay ACTIVE for others


@pytest.mark.ac("ALDW-X14", "ALDW-X17")
def test_identity_api_enforces_roles_server_side_and_is_labelled_simulated(tmp_path):
    app = create_app(tmp_path / "a.db")
    c, keys = TestClient(app), {v: k for k, v in app.state.platform.keys.items()}
    h = lambda p: {"X-ALDW-Key": keys[p]}
    assert c.post("/identity/owner-event", headers=h("auditor"), json={"person": FC, "event": "LEFT"}).status_code == 403
    r = c.get("/identity/ledger/A012", headers=h("auditor")).json()
    assert r["execution"] == "SIMULATED_REVOCATION" and "no SAP system" in r["note"] and r["residual"] == []
    assert c.post("/identity/owner-event", headers=h("owner.finance"), json={"person": FC, "event": "LEFT"}).json()["retirement_triggered"] is False
    assert c.post("/identity/resolve-orphan", headers=h("auditor"), json={"entitlement": "ENT-A012-MCP"}).status_code == 403
    assert c.post("/identity/attempt/ENT-A012-MCP", headers=h("auditor")).json()["result"] == "ACCEPTED"

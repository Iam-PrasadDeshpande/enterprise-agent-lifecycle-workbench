"""Scenario: cross-platform identity lifecycle and orphaned permissions (synthetic SAP + Microsoft Entra ledger).
Revocations are SIMULATED in the local ledger; no live platform is contacted. Registered into the scenario laboratory by scenarios.py."""
from __future__ import annotations
from . import retire as R, runtime, identity as ID
from .domain import Denied
from .driver import actor, drive_retirement, run_to_closure
from .enforce import issue_token

DESCRIPTION = ("Owner leaves -> reassignment + access recertification (no retirement); then retire A012: SAP, Microsoft Entra, delegated and MCP access revoked "
               "(simulated), shared identities kept, undeclared residual access blocks closure until resolved, joint IT-business sign-off")


def run(s, env, r):
    A = "A012"
    fc, dep = ID.person_id("Finance Controller"), ID.person_id("Deputy Finance Controller")
    ops = issue_token(s, "ID-OPS")
    ent = lambda i: s.data("entitlement", i)
    r.views["1_before_owner_change"] = ID.view(s, A)
    # 1. the accountable owner leaves: ownership + recertification, NOT retirement
    out = ID.owner_event(s, actor("owner.finance"), fc, "LEFT")
    r.check("owner leaving triggers no retirement", False, out["retirement_triggered"])
    r.check("A012 flagged as needing a new owner", True, A in out["agents_needing_new_owner"])
    r.check("A012 lifecycle unchanged (PRODUCTION, not suspended)", ("PRODUCTION", False), (s.data("agent", A)["lifecycle_state"], s.data("agent", A)["suspended"]))
    r.check("A012 still executes while ownerless", True, runtime.direct_invoke(s, "DEP-A012-V1", ops)["result"]["count"] >= 1)
    r.check("no retirement request exists", 0, len(s.list("retirement")))
    r.check("delegated access on the leaver's behalf is flagged", "DELEGATION_OF_DEPARTED_OWNER", ent(f"ENT-{A}-DELEG")["flag"])
    r.denies("recertification refused while the owner is still the leaver", "OWNER_NOT_ACTIVE", lambda: ID.recertify(s, actor("sec.reviewer"), A, {}))
    ID.reassign_owner(s, actor("owner.finance"), A, dep)
    r.check("ownership reassigned, recertification pending", ("Deputy Finance Controller", "PENDING_RECERTIFICATION"),
            (s.data("agent", A)["business_owner"], s.data("owner_assignment", A)["status"]))
    keep = {i: "KEEP" for i in s.data("recert", f"RECERT-{A}")["items"]}
    r.denies("the departed owner's delegation cannot simply be kept", "DELEGATION_NOT_KEPT", lambda: ID.recertify(s, actor("sec.reviewer"), A, keep))
    r.denies("recertification by the wrong persona refused", "UNAUTHORIZED_RECERT", lambda: ID.recertify(s, actor("owner.finance"), A, keep))
    ID.recertify(s, actor("sec.reviewer"), A, {**keep, f"ENT-{A}-DELEG": "REISSUE"})
    r.check("access recertified; delegation re-issued for the new owner", ("CERTIFIED", "REVOKED", "ACTIVE"),
            (s.data("owner_assignment", A)["status"], ent(f"ENT-{A}-DELEG")["status"], ent(f"ENT-{A}-DELEG-R")["status"]))
    r.check("A012 still PRODUCTION after recertification", "PRODUCTION", s.data("agent", A)["lifecycle_state"])
    r.views["2_after_recertification"] = ID.view(s, A)
    # 2. tenant drift (undeclared access), then governed retirement
    ID.inject_residual(s, actor("sec.reviewer"), A)
    r.check("a tenant scan finds undeclared access for A012", [f"ENT-{A}-SHADOW"], [x["id"] for x in ID.scan_residual(s, A) if not x["declared"]])
    pre = ID.preview(s, A)
    r.check("impact preview lists REVOKE and RETAIN effects", True, any(x["effect"].startswith("REVOKE") for x in pre) and any(x["effect"].startswith("RETAIN") for x in pre))
    rid = drive_retirement(s, env, "AGENT", A, reason="process retired")
    ID.require_signoff(s, actor("owner.finance"), rid)
    r.check("approved plan carries identity effects", True, bool(s.data("retirement", rid)["plan"].get("identity_effects")))
    out = run_to_closure(s, env, rid)
    r.check("execution reached verification", "VERIFYING", out.get("state"))
    r.views["3_after_revocation_before_closure"] = ID.view(s, A)
    ver = s.data("retirement", rid)["verification"]
    ep = [v for v in ver if v["path"].split(":")[0] in ("SAP", "ENTRA", "MCP", "OTHER")]
    plats = {v["path"].split(":")[0] for v in ep}
    r.check("post-revocation access attempts rejected on SAP, Entra and MCP", True, bool(ep) and all(v["pass"] for v in ep) and {"SAP", "ENTRA", "MCP"} <= plats)
    d11 = s.data("retirement", rid)
    r.check("D11 result is labelled as simulated revocation", ID.EXECUTION, next(x for x in R.steps_status(s, rid) if x["step"] == "D11")["result"]["identity"]["execution"])
    # 3. orphaned permission blocks closure
    r.denies("closure BLOCKED by residual access and missing sign-off", "CLOSURE_CRITERIA_UNMET", lambda: R.close(s, actor("validator.indep"), rid, env))
    r.check("unmet closure criteria: orphan scan and sign-off", ["C10", "C12"], [c["id"] for c in s.data("closure_evidence", f"CLO-{rid}")["criteria"] if not c["met"]])
    r.check("agent not RETIRED while access remains", "RETIREMENT_IN_PROGRESS", s.data("agent", A)["lifecycle_state"])
    r.check("residual scan names the undeclared consent", [f"ENT-{A}-SHADOW"], [x["id"] for x in ID.scan_residual(s, A)])
    r.denies("validator cannot resolve the orphan", "UNAUTHORIZED_ORPHAN_RESOLUTION", lambda: ID.resolve_orphan(s, actor("validator.indep"), f"ENT-{A}-SHADOW"))
    r.denies("no accept-the-risk path", "RESOLUTION_NOT_ALLOWED", lambda: ID.resolve_orphan(s, actor("sec.reviewer"), f"ENT-{A}-SHADOW", "ACCEPT"))
    ID.resolve_orphan(s, actor("sec.reviewer"), f"ENT-{A}-SHADOW")
    r.denies("IT sign-off by the business persona refused", "UNAUTHORIZED_SIGNOFF", lambda: ID.sign(s, actor("owner.finance"), rid, "IT"))
    ID.sign(s, actor("owner.finance"), rid, "BUSINESS")
    ID.sign(s, actor("sec.reviewer"), rid, "IT")
    r.denies("sign-off persona cannot close", "UNAUTHORIZED_CLOSURE", lambda: R.close(s, actor("sec.reviewer"), rid, env))
    clo = R.close(s, actor("validator.indep"), rid, env)
    r.check("closure accepted after residual access resolved and both sign-offs", True, clo["accepted"])
    # 4. verified end state
    r.views["4_after_closure"] = ID.view(s, A)
    r.check("every A012-specific entitlement is REVOKED (SAP, Entra, delegated, MCP)", [], [e["id"] for e in s.list("entitlement", agent_id=A) if e["status"] != "REVOKED"])
    for eid in (f"ENT-{A}-SAPROLE", f"ENT-{A}-SP", f"ENT-{A}-SECRET", f"ENT-{A}-DELEG-R", f"ENT-{A}-MCP", f"ENT-{A}-SHADOW"):
        try:
            ID.attempt_access(s, eid)
            r.check(f"post-revocation attempt with {eid}", "REJECTED", "ACCEPTED", False)
        except Denied as e:
            r.check(f"post-revocation attempt with {eid}", "REJECTED", "REJECTED", e.code in ("SAP_NOT_AUTHORIZED", "ENTRA_ACCESS_REJECTED", "GRANT_REVOKED"))
    shared = ("ENT-SHARED-SAP-COMM", "ENT-SHARED-ENTRA-APPROLE", "ENT-SHARED-ENTRA-GROUP")
    r.check("shared SAP/Entra identities kept ACTIVE for surviving consumers", True,
            all(ent(e)["status"] == "ACTIVE" and A not in ent(e)["consumers"] and bool(ent(e)["consumers"]) for e in shared))
    r.check("surviving agent A013 keeps its entitlements and runs", True,
            ent("ENT-A013-SAPROLE")["status"] == "ACTIVE" and runtime.direct_invoke(s, "DEP-A013-V1", ops)["result"]["count"] >= 1)
    r.check("A012 RETIRED", "RETIRED", s.data("agent", A)["lifecycle_state"])
    r.check("joint sign-off recorded (business and IT)", True, bool(s.data("signoff", rid)["business"] and s.data("signoff", rid)["it"]))
    need = {"OWNER_LEFT", "OWNER_REASSIGNED", "ACCESS_RECERTIFIED", "ORPHAN_REVOKED", "SIGNOFF_BUSINESS", "SIGNOFF_IT", "CLOSURE_ACCEPTED"}
    r.check("evidence recorded for owner change, recertification, orphan, sign-off, closure", True, need <= {e["action"] for e in s.events()})

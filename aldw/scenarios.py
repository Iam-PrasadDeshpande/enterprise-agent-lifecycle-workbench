"""Scenario laboratory. Every run uses a FRESH isolated sandbox DB under artifacts/sessions/<session>/ (so one
session can never affect another or the main estate). Runtime is IN-PROCESS simulation of workers
(evidence class EXECUTED_LOCAL_SANDBOX, runtime=INPROC; tool calls are NOT MCP protocol; business calendar is SIMULATED)."""
from __future__ import annotations
import re, shutil, time
from pathlib import Path
from . import retire as R, depgraph as dg, lifecycle as L, runtime, estate
from .domain import Denied
from .driver import actor, drive_retirement, run_to_closure, approve_all, A001_ACK
from .enforce import issue_token, authorize
from .seed import seed
from .runtime import LocalSandboxAdapter
from . import scn_identity

CATALOG = {
    "successful_retirement": "Retire A001; A002, A003 and external consumers keep working; closure by independent validator",
    "shared_component_protection": "Attempt to retire shared COMP-FINDATA while consumers remain -> blocked",
    "unknown_dependency": "An undeclared consumer appears in runtime observation -> destructive actions blocked",
    "stale_approval": "A dependency changes after approval -> execution refused, reassessment required",
    "in_flight_transaction": "Pending accrual proposal blocks closure until the business owner resolves it",
    "legal_hold": "Legal hold on A001 artifact -> archive copy only, original retained",
    "partial_failure": "Permanent failure at D12 -> RECOVERY_REQUIRED with persisted steps, then resume",
    "emergency_suspension": "Suspend A002 (reversible); lifecycle state unchanged; resume",
    "version_only_retirement": "Retire A002 V1 only; V2 and the agent stay in production",
    "external_consumer_preservation": "External dashboard keeps reading shared data after A001 retirement",
    "brownout_unexpected_consumer": "Unexpected caller during brownout reopens assessment and restores admission",
    "restoration": "Restore retired A001 with verified archive and newly authorized grant (old grant stays revoked)",
    "sap_agent_with_peer_consumer": "SAP-specific A004: a hybrid GCP agent (A014) calls it - blocked until acknowledged; shared SAP credential survives",
    "salesforce_agent_retirement": "Salesforce-specific A006: dedicated Agentforce topic disabled, shared Salesforce credential retained for A007/A008",
    "custom_aif_agent_retirement": "Custom AI Foundation A009: its vector index archived; shared knowledge index and model gateway retained",
    "hybrid_sap_aws_retirement": "Hybrid A012: dedicated SAP tech-user revoked, S3 bucket archived; shared SAP and AWS credentials retained",
    "hybrid_sap_gcp_retirement": "Hybrid A014: dedicated GCP service account revoked, Vertex endpoint disabled; shared GCP credential retained for A015",
    "last_consumer_platform_credential": "Retire A006, A007, A008 in turn; the Salesforce credential becomes a retirement CANDIDATE and is then decommissioned separately",
    "shared_platform_credential_blocked": "Try to retire the shared SAP credential: blocked, with the blast radius across SAP, AWS and GCP hybrids",
    "impact_preview_hybrid": "What-if for hybrid A013 changes nothing, yet shows which SAP/AWS components detach vs stay",
    "cross_platform_identity_lifecycle": scn_identity.DESCRIPTION,
    "full_lifecycle_new_agent": "Register a new AI Foundation agent, pass gates, deploy, run, then retire it end to end",
}


class Rec:
    def __init__(self, name, world):
        self.name, self.w, self.steps, self.views = name, world, [], {}

    def check(self, what, expected, observed, ok=None):
        ok = (expected == observed) if ok is None else ok
        self.steps.append({"what": what, "expected": str(expected), "observed": str(observed), "pass": bool(ok)})
        return ok

    def denies(self, what, code, fn):
        try:
            fn()
            self.check(what, f"DENIED:{code}", "ALLOWED", False)
        except Denied as e:
            self.check(what, f"DENIED:{code}", f"DENIED:{e.code}", e.code == code)

    def result(self):
        return {"scenario": self.name, "passed": all(s["pass"] for s in self.steps), "steps": self.steps,
                "views": self.views, "evidence_class": "EXECUTED_LOCAL_SANDBOX", "runtime": "INPROC (simulated workers; not MCP protocol)",
                "clock": "SIMULATED business calendar", "events": len(self.w.events()), "sim_time": self.w.now().isoformat(),
                "timeline": [{"seq": e["seq"], "action": e["action"], "resource": e["resource"], "result": e["result"], "actor": e["actor"], "class": e["classification"],
                              "sim_time": e["sim_time"][:10]} for e in self.w.events()][-400:]}


def _new(name, session_dir):
    d = Path(session_dir) / name
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
    if d.exists():                       # files still open (Windows) -> never reuse another run's state
        import uuid
        d = d.with_name(f"{name}-{uuid.uuid4().hex[:6]}")
    d.mkdir(parents=True)
    s = seed(str(d / "w.db"))
    return s, R.Env(s, LocalSandboxAdapter(s, "INPROC")), Rec(name, s)


def _a001_retire(s, env, r, ack=A001_ACK):
    rid = drive_retirement(s, env, "AGENT", "A001", ack=ack)
    out = run_to_closure(s, env, rid)
    r.check("execution reached verification", "VERIFYING", out.get("state"))
    return rid


def successful_retirement(s, env, r):
    rid = _a001_retire(s, env, r)
    clo = R.close(s, actor("validator.indep"), rid, env)
    r.check("closure accepted by independent validator", True, clo["accepted"])
    r.check("A001 RETIRED", "RETIRED", s.data("agent", "A001")["lifecycle_state"])
    for a in ("A002", "A003"):
        r.check(f"{a} still PRODUCTION and executes", "PRODUCTION", s.data("agent", a)["lifecycle_state"])
    ops = issue_token(s, "ID-OPS")
    r.denies("A001 invocation after retirement", "AGENT_NOT_ADMITTING", lambda: runtime.direct_invoke(s, "DEP-A001-V1", ops))
    r.check("A002 result after retirement", 6, runtime.direct_invoke(s, "DEP-A002-V1", ops)["result"]["count"])
    r.check("external dashboard works", True, bool(env.run_external()))
    r.check("shared components all ACTIVE", True, all(s.data("component", c)["lifecycle_state"] == "ACTIVE" for c in ("COMP-MCP", "COMP-FINDATA", "COMP-QUEUE", "COMP-OBS")))


def shared_component_protection(s, env, r):
    rid = R.request(s, actor("component.owner"), "COMPONENT", "COMP-FINDATA", "decommission shared data service")
    R.assess(s, actor("exec.operator"), rid)
    ret = s.data("retirement", rid)
    r.check("plan BLOCKED", "BLOCKED", ret["state"])
    codes = {b["code"] for b in ret["plan"]["blockers"]}
    r.check("blocker SHARED_COMPONENT_HAS_CONSUMERS", True, "SHARED_COMPONENT_HAS_CONSUMERS" in codes)
    r.check("component untouched", "ACTIVE", s.data("component", "COMP-FINDATA")["lifecycle_state"])


def unknown_dependency(s, env, r):
    rid_probe = issue_token(s, "ID-EXT-CLOSE")
    s.put("identity", "ID-MYSTERY", {"id": "ID-MYSTERY", "agent_id": None, "owner_resource": "MYSTERY-APP", "grant": "GRANT-EXT-CLOSE", "status": "ACTIVE"})
    t = issue_token(s, "ID-MYSTERY")
    runtime.InProcTools(s, t, "-").call("get_purchase_orders", {})
    rec = dg.reconcile(s, "scenario")
    r.check("undeclared consumer detected from runtime observation", True, bool(rec["undeclared_registered"]))
    st, why = dg.completeness(s, {"COMP-MCP"})
    r.check("completeness UNKNOWN for affected component", "UNKNOWN", st)
    rid = R.request(s, actor("component.owner"), "COMPONENT", "COMP-MCP", "decommission MCP")
    R.assess(s, actor("exec.operator"), rid)
    codes = {b["code"] for b in s.data("retirement", rid)["plan"]["blockers"]}
    r.check("destructive plan blocked", True, bool({"DEPENDENCY_COMPLETENESS_UNKNOWN", "SHARED_COMPONENT_HAS_CONSUMERS"} & codes))


def stale_approval(s, env, r):
    rid = drive_retirement(s, env, "AGENT", "A001", ack=A001_ACK)
    r.check("plan approved", "APPROVED", s.data("retirement", rid)["state"])
    dg.register(s, "scenario", "EXT-DASH", "CONSUMES", "A001", verification="DECLARED_ONLY")
    r.denies("execution refused after dependency change", "PLAN_STALE", lambda: R.run(s, actor("exec.operator"), rid, env))
    r.check("retirement returned to ASSESSING", "ASSESSING", s.data("retirement", rid)["state"])
    r.check("agent untouched", "PRODUCTION", s.data("agent", "A001")["lifecycle_state"])


def in_flight_transaction(s, env, r):
    rid = drive_retirement(s, env, "AGENT", "A001", ack=A001_ACK)
    out = run_to_closure(s, env, rid, resolve_obligations=False)
    r.check("execution waits on open obligation", "OBLIGATIONS_OPEN", out.get("waiting"))
    r.check("agent not RETIRED", "RETIREMENT_IN_PROGRESS", s.data("agent", "A001")["lifecycle_state"])
    oid = [o["id"] for o in s.list("obligation") if o["status"] == "PENDING"][0]
    R.resolve_obligation(s, actor("owner.finance"), oid, "TRANSFERRED_TO_REPLACEMENT")
    out = R.run(s, actor("exec.operator"), rid, env)
    r.check("resumes after resolution", "VERIFYING", out.get("state"))
    R.close(s, actor("validator.indep"), rid, env)
    r.check("closed", "RETIRED", s.data("agent", "A001")["lifecycle_state"])


def legal_hold(s, env, r):
    s.update("component", "COMP-ART-A001", legal_hold=True)
    rid = drive_retirement(s, env, "AGENT", "A001", ack=A001_ACK)
    d = {x["component"]: x for x in s.data("retirement", rid)["plan"]["dispositions"]}
    r.check("artifact disposition under legal hold", "RETAIN", d["COMP-ART-A001"]["disposition"])
    run_to_closure(s, env, rid)
    r.check("artifact retained (not archived-for-disposal)", "RETAINED", s.data("component", "COMP-ART-A001")["operational"])
    r.check("no artifact file deleted", True, len(list((Path(s.path).parent / "agents" / "A001").glob("*.json"))) > 0)


def partial_failure(s, env, r):
    rid = drive_retirement(s, env, "AGENT", "A001", ack=A001_ACK)
    env.faults["D12"] = {"when": "before", "mode": "PERMANENT"}
    try:
        run_to_closure(s, env, rid)
    except Denied as e:
        r.check("failure surfaced", "STEP_FAILED", e.code)
    r.check("state RECOVERY_REQUIRED", "RECOVERY_REQUIRED", s.data("retirement", rid)["state"])
    st = {x["step"]: x["status"] for x in R.steps_status(s, rid)}
    r.check("completed steps persisted (D11 DONE, D12 FAILED)", ("DONE", "FAILED"), (st["D11"], st["D12"]))
    r.check("irreversible D11 not claimed rolled back", "REVOKED", s.data("grant", "GRANT-A001")["status"])
    env.faults.clear()
    out = run_to_closure(s, env, rid)
    r.check("resumed to verification", "VERIFYING", out.get("state"))


def emergency_suspension(s, env, r):
    L.suspend(s, "A002", actor("sec.reviewer"), "suspected misuse")
    ops = issue_token(s, "ID-OPS")
    r.denies("invocation while suspended", "AGENT_SUSPENDED", lambda: runtime.direct_invoke(s, "DEP-A002-V1", ops))
    r.check("lifecycle state unchanged", "PRODUCTION", s.data("agent", "A002")["lifecycle_state"])
    L.resume(s, "A002", actor("owner.finance"))
    r.check("works after resume", 6, runtime.direct_invoke(s, "DEP-A002-V1", ops)["result"]["count"])


def version_only_retirement(s, env, r):
    rid = drive_retirement(s, env, "VERSION", "AV-A002-V1")
    out = run_to_closure(s, env, rid)
    R.close(s, actor("validator.indep"), rid, env)
    r.check("A002 V1 retired", "RETIRED", s.data("agent_version", "AV-A002-V1")["state"])
    r.check("A002 agent unaffected", "PRODUCTION", s.data("agent", "A002")["lifecycle_state"])
    r.check("A002 V2 still ACTIVE and running", ("ACTIVE", "RUNNING"), (s.data("agent_version", "AV-A002-V2")["state"], s.data("deployment", "DEP-A002-V2")["desired_state"]))
    r.check("A002 grant retained", "ACTIVE", s.data("grant", "GRANT-A002")["status"])


def external_consumer_preservation(s, env, r):
    base = env.run_external()
    rid = _a001_retire(s, env, r)
    R.close(s, actor("validator.indep"), rid, env)
    r.check("external dashboard identical output", base, env.run_external())
    r.check("period-close consumer's artifact retained", "ARCHIVED", s.data("component", "COMP-ART-A001")["operational"], ok=s.data("component", "COMP-ART-A001")["operational"] in ("ARCHIVED", "RETAINED"))


def brownout_unexpected_consumer(s, env, r):
    rid = drive_retirement(s, env, "AGENT", "A001", ack=A001_ACK)
    out = R.run(s, actor("exec.operator"), rid, env)
    r.check("brownout in progress", "BROWNOUT_IN_PROGRESS", out.get("waiting"))
    s.put("identity", "ID-SHADOW", {"id": "ID-SHADOW", "agent_id": None, "owner_resource": "SHADOW-BATCH", "grant": "GRANT-OPS", "status": "ACTIVE"})
    t = issue_token(s, "ID-SHADOW")
    r.denies("unexpected consumer rejected during brownout", "AGENT_NOT_ADMITTING", lambda: runtime.direct_invoke(s, "DEP-A001-V1", t))
    s.advance_days(4)
    try:
        R.run(s, actor("exec.operator"), rid, env)
    except Denied as e:
        r.check("assessment reopened", "BROWNOUT_UNEXPECTED_CONSUMER", e.code)
    r.check("retirement BLOCKED", "BLOCKED", s.data("retirement", rid)["state"])
    r.check("admission restored (reversible control)", "OPEN", s.data("agent", "A001")["admission"])
    r.check("agent back to DEPRECATED (not retired)", "DEPRECATED", s.data("agent", "A001")["lifecycle_state"])


def restoration(s, env, r):
    rid = _a001_retire(s, env, r)
    R.close(s, actor("validator.indep"), rid, env)
    r.denies("automatic grant reactivation forbidden", "AUTOMATIC_RESTORATION_FORBIDDEN", lambda: R.reactivate_grant(s, "GRANT-A001"))
    r.denies("restoration without security approval", "SECURITY_APPROVAL_REQUIRED", lambda: R.restore_agent(s, actor("owner.finance"), actor("owner.finance"), "A001", env))
    res = R.restore_agent(s, actor("owner.finance"), actor("sec.reviewer"), "A001", env)
    r.check("old grant remains REVOKED", "REVOKED", res["old_grant_status"])
    r.check("A001 back in PILOT", "PILOT", s.data("agent", "A001")["lifecycle_state"])
    ops = issue_token(s, "ID-OPS")
    r.check("restored A001 executes", True, runtime.direct_invoke(s, res["deployment"], ops)["result"]["total"] > 0)


def _retire_and_close(s, env, r, aid, ack=()):
    rid = drive_retirement(s, env, "AGENT", aid, ack=ack)
    out = run_to_closure(s, env, rid)
    r.check(f"{aid} execution reached verification", "VERIFYING", out.get("state"))
    R.close(s, actor("validator.indep"), rid, env)
    r.check(f"{aid} RETIRED", "RETIRED", s.data("agent", aid)["lifecycle_state"])
    return rid


def _survivors_run(s, r, ids):
    ops = issue_token(s, "ID-OPS")
    ok = all(runtime.direct_invoke(s, f"DEP-{a}-V1", ops)["result"] for a in ids)
    r.check(f"surviving agents still execute: {', '.join(ids)}", True, ok)


def sap_agent_with_peer_consumer(s, env, r):
    rid = R.request(s, actor("owner.finance"), "AGENT", "A004", "retire requisition triage")
    R.assess(s, actor("exec.operator"), rid)
    codes = {b["code"] for b in s.data("retirement", rid)["plan"]["blockers"]}
    r.check("blocked by cross-platform A2A consumer (A014 on GCP)", True, "A2A_CONSUMER_ACTIVE" in codes)
    R.ack_consumer(s, actor("agent.owner"), "A014", "A004", "A014 forecast no longer needs requisition signal")
    R.assess(s, actor("exec.operator"), rid)
    approve_all(s, rid)
    out = run_to_closure(s, env, rid)
    R.close(s, actor("validator.indep"), rid, env)
    r.check("A004 RETIRED", "RETIRED", s.data("agent", "A004")["lifecycle_state"])
    r.check("shared SAP credential still ACTIVE", "ACTIVE", s.data("component", "COMP-CRED-SAP")["lifecycle_state"])
    r.check("shared SAP credential not revoked", "ACTIVE", s.data("grant", "GRANT-PLT-SAP")["status"])
    ops = issue_token(s, "ID-OPS")
    res = runtime.direct_invoke(s, "DEP-A014-V1", ops)["result"]
    r.check("A014 still produces its forecast; peer call degrades visibly", "DEGRADED", res["a2a_peer"]["status"])
    r.check("peer effect recorded in regression evidence", True, "A014" in s.data("retirement", rid)["regression"]["peer_effects"])


def salesforce_agent_retirement(s, env, r):
    fp = estate.footprint(s, "A006")
    r.check("shared Salesforce credential has other consumers", ["A007", "A008"], sorted(next(x for x in fp["shared"] if x["id"] == "COMP-CRED-SFDC")["other_consumers"]))
    _retire_and_close(s, env, r, "A006")
    r.check("dedicated Agentforce topic DISABLED", "DISABLED", s.data("component", "COMP-AGENTFORCE-TOPIC-A006")["operational"])
    r.check("shared Salesforce credential ACTIVE", "ACTIVE", s.data("grant", "GRANT-PLT-SFDC")["status"])
    _survivors_run(s, r, ["A007", "A008"])


def custom_aif_agent_retirement(s, env, r):
    rid = R.request(s, actor("owner.finance"), "AGENT", "A009", "retire policy QA")
    R.assess(s, actor("exec.operator"), rid)
    r.check("blocked by A011 (A2A consumer on same platform)", True, any(b["code"] == "A2A_CONSUMER_ACTIVE" for b in s.data("retirement", rid)["plan"]["blockers"]))
    R.ack_consumer(s, actor("agent.owner"), "A011", "A009", "A011 uses cached policy list")
    R.assess(s, actor("exec.operator"), rid); approve_all(s, rid)
    run_to_closure(s, env, rid); R.close(s, actor("validator.indep"), rid, env)
    r.check("A009 RETIRED", "RETIRED", s.data("agent", "A009")["lifecycle_state"])
    r.check("A009 vector index ARCHIVED", "ARCHIVED", s.data("component", "COMP-VECTOR-INDEX-A009")["operational"])
    r.check("shared knowledge index + model gateway ACTIVE", True, all(s.data("component", c)["lifecycle_state"] == "ACTIVE" for c in ("COMP-AIF-KNOWLEDGE", "COMP-AIF-MODELGW")))
    _survivors_run(s, r, ["A010", "A011"])


def hybrid_sap_aws_retirement(s, env, r):
    plan = R.build_plan(s, "AGENT", "A012")
    d = {x["component"]: x for x in plan["dispositions"]}
    r.check("shared AWS credential DETACH (A013 remains)", "DETACH_AGENT", d["COMP-CRED-AWS"]["disposition"])
    r.check("shared SAP credential DETACH (SAP agents remain)", "DETACH_AGENT", d["COMP-CRED-SAP"]["disposition"])
    r.check("dedicated SAP tech-user will be revoked", "REVOKE_AGENT_GRANT", d["COMP-SAP-TECHUSER-A012"]["disposition"])
    _retire_and_close(s, env, r, "A012")
    r.check("dedicated SAP tech-user grant REVOKED", "REVOKED", s.data("grant", "GRANT-SAP-TECHUSER-A012")["status"])
    r.check("shared SAP platform credential ACTIVE", "ACTIVE", s.data("grant", "GRANT-PLT-SAP")["status"])
    r.check("shared AWS platform credential ACTIVE", "ACTIVE", s.data("grant", "GRANT-PLT-AWS")["status"])
    r.check("A012 S3 bucket ARCHIVED", "ARCHIVED", s.data("component", "COMP-S3-BUCKET-A012")["operational"])
    _survivors_run(s, r, ["A013", "A001", "A002"])


def hybrid_sap_gcp_retirement(s, env, r):
    _retire_and_close(s, env, r, "A014")
    r.check("dedicated GCP service account REVOKED", "REVOKED", s.data("grant", "GRANT-GCP-SA-A014")["status"])
    r.check("Vertex endpoint DISABLED", "DISABLED", s.data("component", "COMP-VERTEX-ENDPOINT-A014")["operational"])
    r.check("shared GCP credential ACTIVE (A015 uses it)", "ACTIVE", s.data("grant", "GRANT-PLT-GCP")["status"])
    r.check("shared SAP credential ACTIVE", "ACTIVE", s.data("grant", "GRANT-PLT-SAP")["status"])
    _survivors_run(s, r, ["A015", "A003"])


def last_consumer_platform_credential(s, env, r):
    for aid in ("A006", "A007"):
        _retire_and_close(s, env, r, aid)
    plan = R.build_plan(s, "AGENT", "A008")
    d = {x["component"]: x for x in plan["dispositions"]}
    r.check("A008 is the LAST known consumer of the Salesforce credential", "REVIEW_FOR_RETIREMENT", d["COMP-CRED-SFDC"]["disposition"])
    _retire_and_close(s, env, r, "A008")
    r.check("credential NOT auto-deleted", "ACTIVE", s.data("component", "COMP-CRED-SFDC")["lifecycle_state"])
    r.check("retirement candidate created for follow-up", True, s.get("candidate", "CAND-COMP-CRED-SFDC") is not None)
    crid = drive_retirement(s, env, "COMPONENT", "COMP-CRED-SFDC", reason="no remaining Salesforce agents")
    out = run_to_closure(s, env, crid)
    r.check("independent component retirement reached verification", "VERIFYING", out.get("state"))
    R.close(s, actor("validator.indep"), crid, env)
    r.check("Salesforce platform credential DECOMMISSIONED", "DECOMMISSIONED", s.data("component", "COMP-CRED-SFDC")["lifecycle_state"])
    r.check("Salesforce credential grant revoked", "REVOKED", s.data("grant", "GRANT-PLT-SFDC")["status"])
    r.check("SAP / AWS / GCP credentials untouched", True, all(s.data("grant", g)["status"] == "ACTIVE" for g in ("GRANT-PLT-SAP", "GRANT-PLT-AWS", "GRANT-PLT-GCP")))
    _survivors_run(s, r, ["A001", "A012", "A014", "A009"])


def shared_platform_credential_blocked(s, env, r):
    rid = R.request(s, actor("component.owner"), "COMPONENT", "COMP-CRED-SAP", "decommission the SAP credential")
    R.assess(s, actor("exec.operator"), rid)
    ret = s.data("retirement", rid)
    r.check("plan BLOCKED", "BLOCKED", ret["state"])
    cons = next(b["detail"] for b in ret["plan"]["blockers"] if b["code"] == "SHARED_COMPONENT_HAS_CONSUMERS")
    techs = {s.data("agent", c)["technology"] for c in cons if s.get("agent", c)}
    r.check("blast radius spans SAP, hybrid SAP+AWS and hybrid SAP+GCP", True, {"SAP", "HYBRID_SAP_AWS", "HYBRID_SAP_GCP"} <= techs)
    r.check("nine or more agents depend on it", True, len([c for c in cons if s.get("agent", c)]) >= 9)
    r.check("credential untouched", "ACTIVE", s.data("grant", "GRANT-PLT-SAP")["status"])


def impact_preview_hybrid(s, env, r):
    before = {k: [o["_v"] for o in s.list(k)] for k in ("agent", "component", "grant", "dependency", "retirement")}
    plan = R.build_plan(s, "AGENT", "A013")
    after = {k: [o["_v"] for o in s.list(k)] for k in before}
    r.check("preview mutates nothing", before, after)
    d = {x["component"]: x["disposition"] for x in plan["dispositions"]}
    r.check("AWS role (dedicated) revoked, shared AWS credential detached", ("REVOKE_AGENT_GRANT", "DETACH_AGENT"), (d["COMP-AWS-ROLE-A013"], d["COMP-CRED-AWS"]))
    r.check("shared SAP credential detached, not deleted", "DETACH_AGENT", d["COMP-CRED-SAP"])


def full_lifecycle_new_agent(s, env, r):
    from . import onboard, telemetry
    aid = onboard.register_agent(s, actor("agent.owner"), "Travel Policy Assistant", "CUSTOM_AIF", "Answers travel policy questions", "LOW")
    r.check("registered as PROPOSED", "PROPOSED", s.data("agent", aid)["lifecycle_state"])
    r.denies("deploy before gates", "AGENT_NOT_READY", lambda: onboard.deploy_agent(s, actor("exec.operator"), env.adapter, aid))
    L.transition(s, "agent", aid, "IN_DEVELOPMENT", actor("agent.owner")); L.transition(s, "agent", aid, "VALIDATING", actor("agent.owner"))
    r.denies("PILOT without gates", "GATES_MISSING", lambda: L.transition(s, "agent", aid, "PILOT", actor("change.approver")))
    for g, who in [("validation_passed", "validator.indep"), ("security_review", "sec.reviewer")]:
        L.record_gate(s, aid, g, actor(who))
    L.transition(s, "agent", aid, "PILOT", actor("change.approver"))
    for g, who in [("architecture_review", "arch.reviewer"), ("business_approval", "owner.finance")]:
        L.record_gate(s, aid, g, actor(who))
    r.denies("PRODUCTION blocked by the signal gate: no promotion-ready telemetry yet (all four human gates passed)", "PROMOTION_BLOCKED", lambda: L.transition(s, "agent", aid, "PRODUCTION", actor("change.approver")))
    telemetry.seed_agent(s, aid, profile="healthy")          # synthetic pilot telemetry that meets the promotion criteria
    L.transition(s, "agent", aid, "PRODUCTION", actor("change.approver"))
    dep = onboard.deploy_agent(s, actor("exec.operator"), env.adapter, aid)
    ops = issue_token(s, "ID-OPS")
    r.check("new agent executes", True, runtime.direct_invoke(s, dep, ops)["result"]["count"] >= 1)
    rid = drive_retirement(s, env, "AGENT", aid, reason="pilot ended")
    out = run_to_closure(s, env, rid)
    R.close(s, actor("validator.indep"), rid, env)
    r.check("new agent RETIRED through the same governed workflow", "RETIRED", s.data("agent", aid)["lifecycle_state"])
    r.check("shared AI Foundation components retained", True, all(s.data("component", c)["lifecycle_state"] == "ACTIVE" for c in ("COMP-CRED-AIF", "COMP-AIF-MODELGW", "COMP-AIF-KNOWLEDGE")))


_FN = {k: globals()[k] for k in ("successful_retirement", "shared_component_protection", "unknown_dependency", "stale_approval",
                                 "in_flight_transaction", "legal_hold", "partial_failure", "emergency_suspension", "version_only_retirement",
                                 "external_consumer_preservation", "brownout_unexpected_consumer", "restoration",
                                 "sap_agent_with_peer_consumer", "salesforce_agent_retirement", "custom_aif_agent_retirement", "hybrid_sap_aws_retirement",
                                 "hybrid_sap_gcp_retirement", "last_consumer_platform_credential", "shared_platform_credential_blocked",
                                 "impact_preview_hybrid", "full_lifecycle_new_agent")}
_FN["cross_platform_identity_lifecycle"] = scn_identity.run


def run_scenario(name, session_dir):
    if name not in _FN:
        raise Denied("UNKNOWN_SCENARIO", name)
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(session_dir))
    s, env, r = _new(name, session_dir)
    try:
        _FN[name](s, env, r)
    except Denied as e:
        r.check("scenario completed without unexpected denial", "no error", f"{e.code}: {e.msg}", False)
    return r.result()

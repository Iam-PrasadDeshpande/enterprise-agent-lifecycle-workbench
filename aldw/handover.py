"""Retirement report and knowledge handover (industry practice: a post-deployment report is preserved alongside the artifacts; knowledge transfer is documented).
Generated automatically when an AGENT retirement is closed; carries a machine-readable successor/deprecation manifest. Owners can append lessons learned.
All content derives from the retirement record, closure evidence and the SYNTHETIC telemetry; nothing is inferred by a model."""
from __future__ import annotations
from . import telemetry as T, signals as SG, cleanup as CL, notice, delegation, evidence
from .domain import Denied
from .lifecycle import has_role, klass


def _names(u):
    if isinstance(u, dict): return sorted(u)
    return sorted({(x["source"] if isinstance(x, dict) else str(x)) for x in (u or [])})


def build(s, rid: str) -> dict:
    ret = s.data("retirement", rid); aid = ret["target"]; ag = s.data("agent", aid); plan = ret["plan"]
    clo = s.data("closure_evidence", f"CLO-{rid}")
    rec = T.records(s, aid)[-30:]; ops = T.ops(s, aid)
    ctx = SG.agent_assessment(s, aid)
    tools = sorted(set(s.data("grant", s.data("identity", ag["identity"])["grant"])["tools"]))
    cl = {}
    for v in CL.view(s, aid):
        cl.setdefault(v["state"], []).append(v["kind"])
    ent = s.list("entitlement", agent_id=aid)
    nt = notice.state(s, rid)
    arch = s.get("archive", f"ARCH-{aid}")
    repl = ret.get("replacement") or s.data("capability", ag["capability"]).get("replacement_capability")
    d = {"id": f"RPT-{rid}", "retirement": rid, "agent": aid, "agent_name": ag["agent_name"], "capability": ag["capability"], "technology": ag["technology"],
         "retired_at_sim": s.now().isoformat(), "reason": ret["reason"], "accountable_owner": ag["business_owner"], "requested_by": ret["requested_by"],
         "successor": repl, "validator": clo["validator"],
         "operating_context": {"as_of": ctx.get("as_of"), "invocations_30d": sum(r["invocations"] for r in rec), "total_cost_30d_usd": round(sum(r["total_cost_usd"] for r in rec), 2),
                               "last_eval_score": rec[-1]["eval_score"] if rec else None, "lifecycle_signals_at_retirement": [x["rule"] for x in ctx.get("deprecation", [])],
                               "model_preset": ops["model_preset"] if ops else None, "evidence_class": "SYNTHETIC_FIXTURE"},
         "consumers": {"notified": nt is not None, "notice": {k: nt[k] for k in ("issued_at", "days", "earliest_execution", "waived")} if nt else None,
                       "known_consumers": _names(plan["upstream_consumers"])},
         "removed": {"cleanup_items": cl, "entitlements_revoked": [e["id"] for e in ent if e["status"] == "REVOKED"], "tools_revoked": tools,
                     "delegation_chains_ended": delegation.residual(s, aid) == []},
         "retained": {"archive_digest": arch["data"].get("digest") if arch else None, "legal_hold": plan["legal_hold_components"], "follow_up_candidates": [x["component"] for x in s.list("candidate", origin=rid)]},
         "closure": {"criteria_met": [c["id"] for c in clo["criteria"] if c["met"]], "exceptions": clo["exceptions"], "residual_risks": clo["residual_risks"]},
         "lessons": [],
         "manifest": {"schema": "aldw.retirement-manifest/1", "agent": aid, "capability": ag["capability"], "successor": repl, "status": "RETIRED", "effective": s.now().date().isoformat(),
                      "tools_revoked": tools, "deployments_removed": sorted(plan["scope"].get("deployments", [])) if isinstance(plan["scope"], dict) else [],
                      "note": "machine-readable successor / deprecation manifest (synthetic; nothing is published)"}}
    ev = evidence.verify_chain(s)
    d["evidence"] = {"chain_ok": ev["ok"], "chain_head_before_report": ev["head"], "events": len(s.events())}
    s.put("retirement_report", d["id"], d)
    s.event(op=rid, actor="retirement-engine", resource=aid, action="RETIREMENT_REPORT_RECORDED", klass="EXECUTED_LOCAL_SANDBOX", extra={"report": d["id"], "successor": repl, "notice_issued": nt is not None})
    return d


def get(s, rid: str):
    o = s.get("retirement_report", f"RPT-{rid}")
    return o["data"] if o else None


def add_lesson(s, actor, rid: str, text: str) -> dict:
    if not has_role(actor, "BUSINESS_OWNER", "AGENT_OWNER", "ARCH_REVIEWER", "SECURITY_REVIEWER"):
        raise Denied("UNAUTHORIZED_LESSON", "owners and reviewers add lessons learned")
    t = (text or "").strip()
    if not 10 <= len(t) <= 1000:
        raise Denied("BAD_LESSON", "10-1000 characters")
    r = get(s, rid)
    if not r:
        raise Denied("NO_REPORT", "the report is generated when the retirement is closed")
    r["lessons"].append({"by": actor["name"], "at": s.now().isoformat(), "text": t})
    s.update("retirement_report", r["id"], lessons=r["lessons"])
    s.event(actor=actor["name"], resource=r["agent"], action="RETIREMENT_LESSON_ADDED", klass=klass(actor), extra={"report": r["id"]})
    return r

"""Consumer notice window before retirement execution (industry practice: announce, give consumers time and a usage report, then retire).
Opt-in per retirement so existing flows are unchanged: once a notice is ISSUED, execution is refused until the simulated notice period has elapsed,
unless the security reviewer records a reasoned waiver (e.g. urgent security retirement). The business calendar is SIMULATED (/clock/advance)."""
from __future__ import annotations
from datetime import timedelta
from . import depgraph as dg, telemetry as T
from .domain import Denied
from .lifecycle import has_role, klass

DEFAULT_DAYS = 14


def usage_report(s, agent: str) -> dict:
    """Who still depends on / calls this agent, plus its recent synthetic usage. Read-only."""
    inbound = [{"consumer": d["source_resource_id"], "relationship": d["relationship_type"], "verification": d["verification_state"]}
               for d in dg.edges(s) if d["target_resource_id"] == agent]
    for i in inbound:
        i["kind"] = "AGENT" if s.get("agent", dg.owner_agent(s, i["consumer"]) or i["consumer"]) else ("EXTERNAL_APPLICATION" if i["consumer"].startswith("EXT-") else "PLATFORM")
    rec = T.records(s, agent)[-30:]
    calls = {}
    for o in s.observations(target=agent):
        calls[o["caller"]] = calls.get(o["caller"], 0) + 1
    return {"agent": agent, "consumers": inbound, "observed_callers": calls,
            "usage_30d": {"invocations": sum(r["invocations"] for r in rec), "active_users": max([r["active_users"] for r in rec] or [0]),
                          "sessions": sum(r["sessions"] for r in rec)} if rec else None,
            "evidence_class": "SYNTHETIC_FIXTURE", "note": "dependency edges + synthetic usage fixture; a real deployment would add gateway logs"}


def state(s, rid: str) -> dict | None:
    o = s.get("retirement_notice", rid)
    if not o:
        return None
    d = o["data"]
    return {**d, "elapsed": d["waived"] is not None or s.now().isoformat() >= d["earliest_execution"]}


def issue(s, actor: dict, rid: str, days: int | None = None) -> dict:
    if not has_role(actor, "BUSINESS_OWNER", "AGENT_OWNER"):
        raise Denied("UNAUTHORIZED_NOTICE", "the business or agent owner issues the consumer notice")
    ret = s.data("retirement", rid)
    if ret["scope_type"] != "AGENT":
        raise Denied("NOTICE_AGENT_ONLY", "consumer notice applies to agent retirements")
    if ret["state"] in ("COMPLETED", "CANCELLED", "EXECUTING", "VERIFYING"):
        raise Denied("NOTICE_TOO_LATE", ret["state"])
    n = DEFAULT_DAYS if days is None else int(days)
    if not 1 <= n <= 90:
        raise Denied("BAD_NOTICE_DAYS", "notice must be 1-90 days")
    if s.get("retirement_notice", rid):
        return state(s, rid)
    rep = usage_report(s, ret["target"])
    now = s.now()
    s.put("retirement_notice", rid, {"id": rid, "retirement": rid, "agent": ret["target"], "issued_at": now.isoformat(), "days": n, "earliest_execution": (now + timedelta(days=n)).isoformat(),
                                     "issued_by": actor["name"], "consumers": sorted({c["consumer"] for c in rep["consumers"]}), "usage_snapshot": rep["usage_30d"], "waived": None})
    s.event(actor=actor["name"], resource=ret["target"], action="RETIREMENT_NOTICE_ISSUED", klass=klass(actor),
            extra={"retirement": rid, "days": n, "consumers": sorted({c["consumer"] for c in rep["consumers"]}), "note": "simulated notice; no real notification is sent"})
    return state(s, rid)


def waive(s, actor: dict, rid: str, reason: str) -> dict:
    if not has_role(actor, "SECURITY_REVIEWER"):
        raise Denied("UNAUTHORIZED_NOTICE_WAIVER", "only the security reviewer may waive the notice period")
    if len((reason or "").strip()) < 10:
        raise Denied("WAIVER_REASON_REQUIRED", "a reasoned waiver (>= 10 characters) is required")
    o = s.data("retirement_notice", rid)
    s.update("retirement_notice", rid, waived={"by": actor["name"], "reason": reason.strip(), "at": s.now().isoformat()})
    s.event(actor=actor["name"], role="SECURITY_REVIEWER", resource=o["agent"], action="RETIREMENT_NOTICE_WAIVED", klass=klass(actor), extra={"retirement": rid, "reason": reason.strip()})
    return state(s, rid)


def enforce(s, ret: dict):
    """Called by retire.run before execution. No notice issued -> no restriction (opt-in)."""
    n = state(s, ret["id"]) if s.get("retirement_notice", ret["id"]) else None
    if n and not n["elapsed"]:
        raise Denied("NOTICE_PERIOD_ACTIVE", f"consumer notice issued {n['issued_at'][:10]}; earliest execution {n['earliest_execution'][:10]} (simulated date {s.now().date()})")

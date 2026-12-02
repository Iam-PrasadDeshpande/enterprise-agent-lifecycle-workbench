"""Incident records (industry practice: response = incident reporting + post-incident review). Opened by a person, from a SAFETY_REVIEW signal
(a human chooses; signals never act on their own), or automatically when a retirement step fails (recorded for review, does not block closure).
Person- or signal-opened incidents against an agent BLOCK its retirement closure (C15) until the security reviewer resolves them with a review note."""
from __future__ import annotations
from . import signals as SG
from .domain import Denied
from .lifecycle import has_role, klass

OPENERS = ("SECURITY_REVIEWER", "EXEC_OPERATOR", "BUSINESS_OWNER", "AGENT_OWNER")


def _new(s, *, agent, resource, source, title, severity, ref, by, blocks, cls):
    for i in s.list("incident", state="OPEN"):
        if i["source"] == source and i["ref"] == ref and i["resource"] == resource:
            return i                                         # no duplicate open incident for the same cause
    iid = f"INC-{len(s.list('incident')) + 1:03d}"
    d = {"id": iid, "agent": agent, "resource": resource, "source": source, "title": title, "severity": severity, "ref": ref, "state": "OPEN", "opened_by": by,
         "opened_at": s.now().isoformat(), "blocks_closure": blocks, "resolution": None, "timeline": [{"at": s.now().isoformat(), "by": by, "what": "opened"}]}
    s.put("incident", iid, d)
    s.event(actor=by, resource=resource, action="INCIDENT_OPENED", klass=cls, extra={"incident": iid, "source": source, "severity": severity, "blocks_closure": blocks, "ref": ref})
    return d


def open_incident(s, actor, agent, title, severity="MEDIUM"):
    if not has_role(actor, *OPENERS):
        raise Denied("UNAUTHORIZED_INCIDENT", "opening an incident requires a security, operator, business or agent-owner role")
    s.data("agent", agent)
    if severity not in ("LOW", "MEDIUM", "HIGH"):
        raise Denied("BAD_SEVERITY", severity)
    if len((title or "").strip()) < 5:
        raise Denied("TITLE_REQUIRED", "describe the incident")
    return _new(s, agent=agent, resource=agent, source="MANUAL", title=title.strip()[:200], severity=severity, ref=None, by=actor["name"], blocks=True, cls=klass(actor))


def from_signal(s, actor, agent, signal_type="SAFETY_REVIEW"):
    if not has_role(actor, "SECURITY_REVIEWER"):
        raise Denied("UNAUTHORIZED_INCIDENT", "the security reviewer opens an incident from a safety signal")
    sig = next((x for x in SG.compute_agent(s, agent) if x["type"] == signal_type), None)
    if signal_type != "SAFETY_REVIEW" or not sig:
        raise Denied("NO_SUCH_SIGNAL", f"no active {signal_type} signal for {agent}")
    return _new(s, agent=agent, resource=agent, source="SIGNAL", title="; ".join(sig["reasons"])[:200], severity="HIGH", ref=sig["id"], by=actor["name"], blocks=True, cls=klass(actor))


def auto_from_retirement(s, rid):
    ret = s.data("retirement", rid)
    ag = ret["target"] if ret["scope_type"] == "AGENT" else None
    return _new(s, agent=ag, resource=ret["target"], source="RETIREMENT_FAILURE", title=f"retirement {rid} step failed; recovery required", severity="MEDIUM", ref=rid,
                by="retirement-engine", blocks=False, cls="EXECUTED_LOCAL_SANDBOX")


def resolve(s, actor, iid, review):
    if not has_role(actor, "SECURITY_REVIEWER"):
        raise Denied("UNAUTHORIZED_INCIDENT_RESOLUTION", "the security reviewer resolves incidents")
    if len((review or "").strip()) < 10:
        raise Denied("REVIEW_REQUIRED", "a post-incident review note (>= 10 characters) is required")
    i = s.data("incident", iid)
    if i["state"] != "OPEN":
        return i
    tl = i["timeline"] + [{"at": s.now().isoformat(), "by": actor["name"], "what": "resolved with review"}]
    s.update("incident", iid, state="RESOLVED", resolution={"by": actor["name"], "review": review.strip(), "at": s.now().isoformat()}, timeline=tl)
    s.event(actor=actor["name"], role="SECURITY_REVIEWER", resource=i["resource"], action="INCIDENT_RESOLVED", klass=klass(actor), extra={"incident": iid, "review": review.strip()})
    return s.data("incident", iid)


def blocking(s, agent):
    return [i["id"] for i in s.list("incident", agent=agent, state="OPEN") if i["blocks_closure"]]

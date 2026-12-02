"""Cross-platform identity & entitlement lifecycle (SYNTHETIC SAP + Microsoft Entra ledger).

Everything here is a MODEL held in the local sandbox store. No SAP system, Microsoft tenant or real directory is
contacted: a "revocation" flips a record in the ledger and is evidence class EXECUTED_LOCAL_SANDBOX / SIMULATED_REVOCATION,
never LIVE_PLATFORM_EXECUTION. An adapter that would call SAP authorization APIs or Microsoft Graph is out of scope.

Reuses the existing mechanisms: roles + DEMO personas, the evidence chain, grants (revoke_grant), the D11/D15 retirement
steps and the closure criteria in retire.py. Adds: accountable-owner register, owner leaver/mover handling with access
recertification (no automatic retirement), entitlement inventory, residual (orphaned) access scan, joint IT-business sign-off.
"""
from __future__ import annotations
import re
from .domain import Denied
from .enforce import revoke_grant
from .lifecycle import has_role, klass

EXECUTION = "SIMULATED_REVOCATION"           # label carried on every revoke result: not a live platform call
OWNER_BY_TECH = {"SAP": "Finance Controller", "HYBRID_SAP_AWS": "Finance Controller", "HYBRID_SAP_GCP": "Finance Controller",
                 "SALESFORCE": "Sales Operations Lead", "CUSTOM_AIF": "Knowledge Management Lead"}
EXTRA_PEOPLE = ["Deputy Finance Controller"]
TYPE_PLATFORM = {"MCP_TOOL_GRANT": "MCP", "SAP_ROLE": "SAP", "SAP_COMM_USER": "SAP", "SAP_TECH_USER": "SAP", "ENTRA_SERVICE_PRINCIPAL": "ENTRA",
                 "ENTRA_CLIENT_SECRET": "ENTRA", "ENTRA_DELEGATED_CONSENT": "ENTRA", "ENTRA_APP_ROLE": "ENTRA", "ENTRA_GROUP": "ENTRA", "PLATFORM_PRINCIPAL": "OTHER"}
REJECT_CODE = {"SAP": "SAP_NOT_AUTHORIZED", "ENTRA": "ENTRA_ACCESS_REJECTED", "MCP": "GRANT_REVOKED", "OTHER": "PRINCIPAL_REVOKED"}


def person_id(name): return "PERSON-" + re.sub(r"[^A-Z0-9]+", "-", str(name).upper()).strip("-")


def _ent(s, id, agent, typ, principal, scope, *, grant=None, consumers=None, on_behalf_of=None, declared=True, discovered="DECLARED", detail=""):
    s.put("entitlement", id, {"id": id, "agent_id": agent, "type": typ, "platform": TYPE_PLATFORM[typ], "principal": principal, "scope": scope, "grant": grant,
                              "consumers": sorted(consumers or []), "on_behalf_of": on_behalf_of, "declared": declared, "discovered": discovered, "status": "ACTIVE",
                              "flag": None, "detail": detail, "synthetic": True})


def _ensure_person(s, name):
    pid = person_id(name)
    if not s.get("person", pid):
        s.put("person", pid, {"id": pid, "name": name, "status": "ACTIVE"})
    return pid


def ensure_shared(s):
    """Shared identities (one SAP communication user, one Entra app role, one Entra group). Consumers are added per agent."""
    if s.get("entitlement", "ENT-SHARED-SAP-COMM"):
        return
    for n in list(OWNER_BY_TECH.values()) + EXTRA_PEOPLE:
        _ensure_person(s, n)
    _ent(s, "ENT-SHARED-SAP-COMM", None, "SAP_COMM_USER", "ZALDW_COMM (SAP communication user, shared)", "SHARED", grant="GRANT-PLT-SAP", detail="SAP communication arrangement used by every SAP-connected agent")
    _ent(s, "ENT-SHARED-ENTRA-APPROLE", None, "ENTRA_APP_ROLE", "app-aldw-graph (Directory.Read.All app role, shared)", "SHARED", detail="Shared Microsoft Graph application role")
    _ent(s, "ENT-SHARED-ENTRA-GROUP", None, "ENTRA_GROUP", "grp-aldw-agents (security group, shared)", "SHARED", detail="Group that all agent service principals are members of")


def provision(s, aid, spec, owner):
    """Create the agent's entitlement inventory (idempotent) and its accountable-owner assignment."""
    ensure_shared(s)
    oid = _ensure_person(s, owner)
    sap = "PLT-SAP" in spec["platforms"]
    a = s.data("agent", aid)
    _ent(s, f"ENT-{aid}-MCP", aid, "MCP_TOOL_GRANT", f"ID-{aid} (MCP tool grant)", "AGENT_SPECIFIC", grant=a["identity"].replace("ID-", "GRANT-"), detail="tools this agent may call through the MCP gateway")
    _ent(s, f"ENT-{aid}-SP", aid, "ENTRA_SERVICE_PRINCIPAL", f"sp-aldw-{aid.lower()} (Entra service principal)", "AGENT_SPECIFIC")
    _ent(s, f"ENT-{aid}-SECRET", aid, "ENTRA_CLIENT_SECRET", f"sp-aldw-{aid.lower()} client credential", "AGENT_SPECIFIC", detail="credential value never stored; ledger tracks existence and state only")
    _ent(s, f"ENT-{aid}-DELEG", aid, "ENTRA_DELEGATED_CONSENT", f"sp-aldw-{aid.lower()} · Mail.Read + Files.Read.All on behalf of {owner}", "AGENT_SPECIFIC", on_behalf_of=oid, detail="delegated (user-context) access tied to the accountable owner")
    shared = ["ENT-SHARED-ENTRA-APPROLE", "ENT-SHARED-ENTRA-GROUP"] + (["ENT-SHARED-SAP-COMM"] if sap else [])
    if sap:
        _ent(s, f"ENT-{aid}-SAPROLE", aid, "SAP_ROLE", f"Z_AGENT_{aid}_RO (SAP authorization role)", "AGENT_SPECIFIC", detail="agent-specific SAP authorization role")
    for c in s.list("component", owner_agent=aid):
        if c.get("grant") and c["component_type"] in ("Service identity", "Credential or grant") and not c["id"].startswith(("COMP-ID-", "COMP-GRANT-")):
            typ = "SAP_TECH_USER" if "SAP-TECHUSER" in c["id"] else "PLATFORM_PRINCIPAL"
            _ent(s, f"ENT-{aid}-{c['id'].split('-')[1]}", aid, typ, f"{c['name']}", "AGENT_SPECIFIC", grant=c["grant"], detail="dedicated platform principal (see component)")
    for sid in shared:
        e = s.data("entitlement", sid)
        s.update("entitlement", sid, consumers=sorted(set(e["consumers"]) | {aid}))
    s.put("owner_assignment", aid, {"id": aid, "agent_id": aid, "owner": oid, "owner_name": owner, "status": "CERTIFIED", "history": []})
    if s.data("agent", aid).get("business_owner") != owner:
        s.update("agent", aid, business_owner=owner)


# ------------------------------------------------------------------------------------ read views
def ledger(s, agent=None):
    rows = s.list("entitlement")
    return [r for r in rows if agent is None or r["agent_id"] == agent or agent in r["consumers"] or agent in r.get("former_consumers", [])]


def view(s, agent):
    """Permission view for one agent: its own entitlements plus the shared ones it consumes, with the state of each."""
    out = []
    for e in ledger(s, agent):
        own = e["agent_id"] == agent
        out.append({"id": e["id"], "platform": e["platform"], "type": e["type"], "principal": e["principal"], "scope": e["scope"],
                    "status": e["status"] if own else ("ACTIVE" if agent in e["consumers"] else "DETACHED"), "shared_with": [c for c in e["consumers"] if c != agent],
                    "declared": e["declared"], "flag": e.get("flag"), "on_behalf_of": e.get("on_behalf_of")})
    return out


def preview(s, agent):
    """What-if (read only): what retiring the agent would do to each entitlement."""
    rows = []
    for v in view(s, agent):
        if v["scope"] == "AGENT_SPECIFIC":
            eff = "REVOKE (agent-specific)" if v["status"] == "ACTIVE" else f"already {v['status']}"
        else:
            eff = "RETAIN (still serves " + ", ".join(v["shared_with"]) + ")" if v["shared_with"] else "LAST CONSUMER: detach, keep, review for retirement"
        rows.append({**v, "effect": eff})
    return rows


def owners(s):
    return {"people": s.list("person"), "assignments": s.list("owner_assignment"), "recertifications": s.list("recert")}


def scan_residual(s, agent):
    """Access still ACTIVE for an agent that is (being) retired: agent-specific entitlements (declared or discovered) and unreleased shared links."""
    res = [{"id": e["id"], "platform": e["platform"], "type": e["type"], "principal": e["principal"], "declared": e["declared"], "discovered": e["discovered"], "problem": "ACTIVE agent-specific entitlement"}
           for e in s.list("entitlement", agent_id=agent) if e["status"] == "ACTIVE"]
    res += [{"id": e["id"], "platform": e["platform"], "type": e["type"], "principal": e["principal"], "declared": True, "discovered": "DECLARED", "problem": "retired agent still listed as consumer"}
            for e in s.list("entitlement") if e["scope"] == "SHARED" and agent in e["consumers"]]
    return res


def attempt_access(s, ent_id):
    """Simulated access attempt with the entitlement. Returns normally when the (synthetic) platform would accept it, else raises Denied."""
    e = s.data("entitlement", ent_id)
    if e["status"] != "ACTIVE":
        raise Denied(REJECT_CODE[e["platform"]], f"{e['platform']} (simulated) rejects {e['principal']}: {e['status']}")
    return {"accepted": True, "platform": e["platform"]}


# ------------------------------------------------------------------------------------ retirement hooks (called from retire.py)
def revoke_for_retirement(s, agent, rid):
    """D11: revoke the agent-specific entitlements, detach the agent from shared ones (never revoke a shared one). SIMULATED."""
    revoked, detached, kept_last = [], [], []
    for e in s.list("entitlement", agent_id=agent):
        if e["scope"] != "AGENT_SPECIFIC" or e["status"] != "ACTIVE" or not e["declared"]:
            continue                                                 # undeclared access is NOT silently revoked: the residual scan must surface it
        if e["grant"] and s.data("grant", e["grant"])["status"] == "ACTIVE":
            revoke_grant(s, e["grant"], f"retirement {rid} entitlement {e['id']}", security=False)
        s.update("entitlement", e["id"], status="REVOKED", revoked_by=rid, revoked_at=s.now().isoformat(), execution=EXECUTION)
        revoked.append(e["id"])
    for e in s.list("entitlement", scope="SHARED"):
        if agent in e["consumers"]:
            rest = [c for c in e["consumers"] if c != agent]
            s.update("entitlement", e["id"], consumers=rest, former_consumers=sorted(set(e.get("former_consumers", [])) | {agent}), flag=None if rest else "LAST_CONSUMER_REVIEW_FOR_RETIREMENT")
            detached.append(e["id"])
            if not rest:
                kept_last.append(e["id"])
    return {"entitlements_revoked": revoked, "shared_detached_not_revoked": detached, "shared_now_without_consumer": kept_last, "execution": EXECUTION,
            "note": "simulated revocation in the local ledger; no SAP system or Microsoft tenant was contacted"}


def probes(s, agent):
    """D15: one access attempt per revoked agent-specific entitlement; every one must be rejected."""
    out = []
    for e in s.list("entitlement", agent_id=agent):
        if e.get("revoked_by"):
            try:
                attempt_access(s, e["id"])
                out.append({"path": f"{e['platform']}:{e['type']}:{e['id']}", "expected": "DENIED", "observed": "ALLOWED", "pass": False})
            except Denied as d:
                out.append({"path": f"{e['platform']}:{e['type']}:{e['id']}", "expected": "DENIED", "observed": d.code, "pass": True})
    return out


def survivors_ok(s, agent):
    """Shared entitlements that still have consumers must be ACTIVE and usable by a surviving consumer."""
    bad = []
    for e in s.list("entitlement", scope="SHARED"):
        if e["consumers"] and agent not in e["consumers"]:
            try:
                attempt_access(s, e["id"])
            except Denied:
                bad.append(e["id"])
    return bad


# ------------------------------------------------------------------------------------ drift / orphan handling
def inject_residual(s, actor, agent):
    """DEMO helper: simulate access that exists in the tenant but was never declared in the ALDW inventory (shadow consent granted out of band)."""
    if not has_role(actor, "SECURITY_REVIEWER", "EXEC_OPERATOR", "COMPONENT_OWNER"):
        raise Denied("UNAUTHORIZED_DRIFT_SIM", "simulating tenant drift requires an operator or security role")
    s.data("agent", agent)
    eid = f"ENT-{agent}-SHADOW"
    if s.get("entitlement", eid):
        return s.data("entitlement", eid)
    _ent(s, eid, agent, "ENTRA_DELEGATED_CONSENT", f"sp-aldw-{agent.lower()} · Sites.Read.All consent granted ad hoc in the tenant", "AGENT_SPECIFIC", declared=False, discovered="TENANT_SCAN",
         detail="not in the ALDW inventory; found by a tenant scan (synthetic)")
    s.event(actor=actor["name"], resource=agent, action="RESIDUAL_ACCESS_SIMULATED", klass="SYNTHETIC_FIXTURE", extra={"entitlement": eid, "note": "simulated out-of-band drift"})
    return s.data("entitlement", eid)


def resolve_orphan(s, actor, ent_id, resolution="REVOKE"):
    if not has_role(actor, "SECURITY_REVIEWER"):
        raise Denied("UNAUTHORIZED_ORPHAN_RESOLUTION", "residual access is resolved by the security reviewer")
    if resolution != "REVOKE":
        raise Denied("RESOLUTION_NOT_ALLOWED", "only REVOKE closes a residual permission; there is no accept-the-risk path")
    e = s.data("entitlement", ent_id)
    if e["status"] != "ACTIVE":
        return e
    if e["grant"] and s.data("grant", e["grant"])["status"] == "ACTIVE":
        revoke_grant(s, e["grant"], f"orphan resolution {ent_id}", security=True)
    s.update("entitlement", ent_id, status="REVOKED", revoked_by="ORPHAN_RESOLUTION", revoked_at=s.now().isoformat(), execution=EXECUTION)
    s.event(actor=actor["name"], role="SECURITY_REVIEWER", resource=ent_id, action="ORPHAN_REVOKED", klass=klass(actor), extra={"agent": e["agent_id"], "execution": EXECUTION})
    return s.data("entitlement", ent_id)


# ------------------------------------------------------------------------------------ joint IT-business sign-off
def require_signoff(s, actor, rid):
    if not has_role(actor, "BUSINESS_OWNER", "EXEC_OPERATOR"):
        raise Denied("UNAUTHORIZED_SIGNOFF_SETUP", "business owner or execution operator opens the joint sign-off")
    s.data("retirement", rid)
    if not s.get("signoff", rid):
        s.put("signoff", rid, {"id": rid, "retirement": rid, "required": True, "business": None, "it": None})
        s.event(op=rid, actor=actor["name"], resource=rid, action="JOINT_SIGNOFF_REQUIRED", klass=klass(actor))
    return s.data("signoff", rid)


def sign(s, actor, rid, side):
    ret = s.data("retirement", rid)
    so = s.get("signoff", rid)
    if not so:
        raise Denied("SIGNOFF_NOT_OPENED", rid)
    need = {"BUSINESS": "BUSINESS_OWNER", "IT": "SECURITY_REVIEWER"}.get(side)
    if not need:
        raise Denied("BAD_SIGNOFF_SIDE", side)
    if not has_role(actor, need):
        raise Denied("UNAUTHORIZED_SIGNOFF", f"{side} sign-off requires {need}")
    if ret["state"] != "VERIFYING":
        raise Denied("NOT_VERIFYING", f"sign-off is given on verified evidence (state {ret['state']})")
    if not ret.get("verification") or not all(v["pass"] for v in ret["verification"]):
        raise Denied("VERIFICATION_FAILED", "cannot sign off failed verification")
    s.update("signoff", rid, **{side.lower(): {"by": actor["name"], "at": s.now().isoformat()}})
    s.event(op=rid, actor=actor["name"], role=need, resource=rid, action=f"SIGNOFF_{side}", klass=klass(actor))
    return s.data("signoff", rid)


def signoff_state(s, rid):
    so = s.get("signoff", rid)
    return None if not so else so["data"]


# ------------------------------------------------------------------------------------ owner leaver / mover + recertification
def owner_event(s, actor, person, event):
    """The accountable owner leaves (LEFT) or changes role (ROLE_CHANGED). Agents are NOT retired or suspended: ownership becomes
    unavailable, recertification is opened and delegated access made on the person's behalf is flagged."""
    if not has_role(actor, "BUSINESS_OWNER", "SECURITY_REVIEWER"):
        raise Denied("UNAUTHORIZED_OWNER_EVENT", "the HR/IAM trigger is recorded by business owner or security reviewer")
    if event not in ("LEFT", "ROLE_CHANGED"):
        raise Denied("BAD_OWNER_EVENT", event)
    p = s.data("person", person)
    s.update("person", person, status=event)
    affected = []
    for a in s.list("owner_assignment", owner=person):
        s.update("owner_assignment", a["id"], status="OWNER_UNAVAILABLE", history=a["history"] + [{"event": event, "at": s.now().isoformat()}])
        items = []
        for e in s.list("entitlement", agent_id=a["agent_id"]):
            if e["status"] != "ACTIVE":
                continue
            items.append(e["id"])
            if e.get("on_behalf_of") == person:
                s.update("entitlement", e["id"], flag="DELEGATION_OF_DEPARTED_OWNER" if event == "LEFT" else "DELEGATION_OWNER_ROLE_CHANGED")
        s.put("recert", f"RECERT-{a['agent_id']}", {"id": f"RECERT-{a['agent_id']}", "agent_id": a["agent_id"], "reason": f"owner {p['name']} {event}", "state": "OPEN", "items": items, "decisions": {}})
        affected.append(a["agent_id"])
    s.event(actor=actor["name"], role="BUSINESS_OWNER", resource=person, action=f"OWNER_{event}", klass=klass(actor),
            extra={"agents_affected": affected, "retired": [], "suspended": [], "note": "no automatic retirement or suspension"})
    return {"person": person, "event": event, "agents_needing_new_owner": affected, "retirement_triggered": False}


def reassign_owner(s, actor, agent, new_person):
    if not has_role(actor, "BUSINESS_OWNER"):
        raise Denied("UNAUTHORIZED_REASSIGN", "ownership is reassigned by the business owner")
    asg = s.data("owner_assignment", agent)
    np_ = s.data("person", new_person)
    if np_["status"] != "ACTIVE":
        raise Denied("NEW_OWNER_NOT_ACTIVE", np_["name"])
    s.update("owner_assignment", agent, owner=new_person, owner_name=np_["name"], status="PENDING_RECERTIFICATION", history=asg["history"] + [{"event": "REASSIGNED", "to": np_["name"], "at": s.now().isoformat()}])
    s.update("agent", agent, business_owner=np_["name"])
    if not s.get("recert", f"RECERT-{agent}"):
        s.put("recert", f"RECERT-{agent}", {"id": f"RECERT-{agent}", "agent_id": agent, "reason": "owner reassigned", "state": "OPEN",
                                            "items": [e["id"] for e in s.list("entitlement", agent_id=agent) if e["status"] == "ACTIVE"], "decisions": {}})
    s.event(actor=actor["name"], role="BUSINESS_OWNER", resource=agent, action="OWNER_REASSIGNED", klass=klass(actor), extra={"from": asg["owner_name"], "to": np_["name"], "lifecycle_state": s.data("agent", agent)["lifecycle_state"]})
    return s.data("owner_assignment", agent)


def recertify(s, actor, agent, decisions):
    """decisions: {entitlement_id: KEEP | REVOKE | REISSUE}. REISSUE replaces a delegation with one on behalf of the NEW owner."""
    if not has_role(actor, "SECURITY_REVIEWER"):
        raise Denied("UNAUTHORIZED_RECERT", "access recertification is performed by the security reviewer with the new owner")
    asg, rc = s.data("owner_assignment", agent), s.data("recert", f"RECERT-{agent}")
    if s.data("person", asg["owner"])["status"] != "ACTIVE":
        raise Denied("OWNER_NOT_ACTIVE", "reassign ownership before recertifying")
    missing = [i for i in rc["items"] if i not in decisions]
    if missing:
        raise Denied("RECERT_INCOMPLETE", ",".join(missing))
    for i, d in decisions.items():
        if i not in rc["items"]:
            continue
        e = s.data("entitlement", i)
        if d not in ("KEEP", "REVOKE", "REISSUE"):
            raise Denied("BAD_DECISION", d)
        if d == "KEEP" and e.get("flag") in ("DELEGATION_OF_DEPARTED_OWNER", "DELEGATION_OWNER_ROLE_CHANGED"):
            raise Denied("DELEGATION_NOT_KEPT", f"{i} is delegated on behalf of the previous owner: REVOKE or REISSUE")
    for i, d in decisions.items():
        if i not in rc["items"]:
            continue
        e = s.data("entitlement", i)
        if d in ("REVOKE", "REISSUE"):
            if e["grant"] and s.data("grant", e["grant"])["status"] == "ACTIVE":
                revoke_grant(s, e["grant"], f"recertification {agent}", security=False)
            s.update("entitlement", i, status="REVOKED", revoked_by="RECERTIFICATION", revoked_at=s.now().isoformat(), execution=EXECUTION)
        if d == "REISSUE":
            nid = i + "-R"
            _ent(s, nid, agent, e["type"], e["principal"].split(" on behalf of")[0] + f" on behalf of {asg['owner_name']}", "AGENT_SPECIFIC", on_behalf_of=asg["owner"], detail="re-issued after owner change")
        elif d == "KEEP":
            s.update("entitlement", i, flag=None, recertified_by=actor["name"])
    s.update("recert", f"RECERT-{agent}", state="CERTIFIED", decisions=decisions)
    s.update("owner_assignment", agent, status="CERTIFIED", history=asg["history"] + [{"event": "RECERTIFIED", "at": s.now().isoformat()}])
    s.event(actor=actor["name"], role="SECURITY_REVIEWER", resource=agent, action="ACCESS_RECERTIFIED", klass=klass(actor), extra={"decisions": decisions, "lifecycle_state": s.data("agent", agent)["lifecycle_state"]})
    return s.data("recert", f"RECERT-{agent}")

"""Service-layer lifecycle: the ONLY place state changes. UI/API call these; undefined or unauthorized
transitions are rejected here (server-side)."""
from __future__ import annotations
from .domain import SMS, Denied, AGENT_GATES
from .store import Store

ENGINE = {"name": "ENGINE", "roles": [], "engine": True}
GATE_ROLE = {"validation_passed": "INDEPENDENT_VALIDATOR", "security_review": "SECURITY_REVIEWER",
             "architecture_review": "ARCH_REVIEWER", "business_approval": "BUSINESS_OWNER"}
STATE_FIELD = {"agent": "lifecycle_state", "deployment": "state", "component": "lifecycle_state", "retirement": "state"}

def has_role(actor, *roles): return bool(set(actor.get("roles", [])) & set(roles))
def klass(actor): return "DEMO_APPROVAL" if actor.get("demo", True) else "HUMAN_APPROVAL"

def transition(store: Store, kind: str, id: str, to: str, actor: dict, *, reason: str = "", ctx=None):
    try:
        return _transition(store, kind, id, to, actor, reason=reason, ctx=ctx)
    except Denied as e:
        if e.code == "PROMOTION_BLOCKED":      # the rejected transaction rolled back its own events: persist the refusal as evidence
            store.event(actor=actor["name"], resource=id, action="TRANSITION PILOT->PRODUCTION", result=f"REJECTED:PROMOTION_BLOCKED:{e.msg}", klass="SYNTHETIC_FIXTURE")
        raise


def _transition(store: Store, kind: str, id: str, to: str, actor: dict, *, reason: str = "", ctx=None):
    sm, fld = SMS[kind], STATE_FIELD[kind]
    with store.tx():
        o = store.get(kind, id)
        if not o: raise Denied("NOT_FOUND", f"{kind}/{id}")
        cur = o["data"][fld]
        rule = sm.get((cur, to))
        if not rule:
            store.event(actor=actor["name"], resource=id, action=f"TRANSITION {cur}->{to}", result="REJECTED:UNDEFINED_TRANSITION", klass="EXECUTED_LOCAL_SANDBOX")
            raise Denied("UNDEFINED_TRANSITION", f"{kind} {cur}->{to}")
        if rule["engine"] and not actor.get("engine"):
            raise Denied("ENGINE_ONLY_TRANSITION", f"{cur}->{to} may only be performed by the governed workflow")
        if not rule["engine"] and not has_role(actor, *rule["roles"]):
            store.event(actor=actor["name"], resource=id, action=f"TRANSITION {cur}->{to}", result="REJECTED:UNAUTHORIZED")
            raise Denied("UNAUTHORIZED_TRANSITION", f"requires one of {sorted(rule['roles'])}")
        if kind == "agent":
            missing = [g for g in rule["gates"] if not o["data"].get("gates", {}).get(g)]
            if missing:
                store.event(actor=actor["name"], resource=id, action=f"TRANSITION {cur}->{to}", result=f"REJECTED:GATES_MISSING:{missing}")
                raise Denied("GATES_MISSING", ",".join(missing))
            if (cur, to) == ("PILOT", "PRODUCTION"):          # signal-driven gate: IN ADDITION to the four human gates
                from . import signals
                signals.promotion_gate(store, id, actor)
        before = {fld: cur}
        o["data"][fld] = to
        o["data"].setdefault("history", []).append({"from": cur, "to": to, "by": actor["name"], "at": store.now().isoformat(), "reason": reason})
        store.put(kind, id, o["data"], o["version"])
        store.event(actor=actor["name"], role=",".join(actor.get("roles", [])) or "ENGINE", resource=id, action=f"TRANSITION {cur}->{to}",
                    before=before, after={fld: to}, extra={"reversible": rule["reversible"], "reason": reason})
        return o["data"]

def record_gate(store, agent_id, gate, actor, *, passed=True, evidence="-"):
    if gate not in AGENT_GATES: raise Denied("UNKNOWN_GATE", gate)
    if not has_role(actor, GATE_ROLE[gate]): raise Denied("UNAUTHORIZED_GATE", f"{gate} requires {GATE_ROLE[gate]}")
    a = store.data("agent", agent_id)
    a.setdefault("gates", {})[gate] = passed
    store.update("agent", agent_id, gates=a["gates"])
    store.event(actor=actor["name"], role=GATE_ROLE[gate], resource=agent_id, action=f"GATE:{gate}={passed}", klass=klass(actor), extra={"evidence": evidence})

def suspend(store, agent_id, actor, reason):
    """Operational emergency suspension: reversible, distinct from retirement; lifecycle_state is untouched."""
    if not has_role(actor, "SECURITY_REVIEWER", "BUSINESS_OWNER", "EXEC_OPERATOR"): raise Denied("UNAUTHORIZED_SUSPEND")
    store.update("agent", agent_id, suspended=True, suspension_reason=reason)
    store.event(actor=actor["name"], resource=agent_id, action="EMERGENCY_SUSPEND", extra={"reason": reason}, klass=klass(actor))

def resume(store, agent_id, actor):
    if not has_role(actor, "SECURITY_REVIEWER", "BUSINESS_OWNER"): raise Denied("UNAUTHORIZED_RESUME")
    store.update("agent", agent_id, suspended=False, suspension_reason=None)
    store.event(actor=actor["name"], resource=agent_id, action="RESUME_FROM_SUSPENSION", klass=klass(actor))

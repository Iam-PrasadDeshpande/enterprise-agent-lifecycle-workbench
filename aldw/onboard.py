"""Development-cycle entry points: register a new agent (PROPOSED), then deploy it once it is PILOT/PRODUCTION.
Both go through the same service layer/roles as everything else; nothing here bypasses lifecycle gates."""
from __future__ import annotations
import re
from . import depgraph as dg
from .domain import Denied
from .estate import AGENTS, PLATFORMS, TEMPLATE_BY_TECH, TECH_LABEL, provision_agent, provision_deployment
from .lifecycle import has_role, klass
from .store import Store


def _A(store):
    def A(*a, **k):
        return dg.register(store, "onboarding", *a, verification="DECLARED_ONLY", observation="NONE", **k)
    return A


def register_agent(store: Store, actor: dict, name: str, technology: str, purpose: str, risk: str = "MEDIUM", peer: str | None = None) -> str:
    if not has_role(actor, "AGENT_OWNER"):
        raise Denied("UNAUTHORIZED_REGISTER", "registering an agent requires AGENT_OWNER")
    if technology not in TEMPLATE_BY_TECH:
        raise Denied("BAD_TECHNOLOGY", technology)
    if risk not in ("LOW", "MEDIUM", "HIGH"):
        raise Denied("BAD_RISK", risk)
    if peer and not store.get("agent", peer):
        raise Denied("UNKNOWN_PEER", peer)
    wl, platforms = TEMPLATE_BY_TECH[technology]
    n = max([int(re.sub(r"\D", "", a["id"]) or 0) for a in store.list("agent")] + [0]) + 1
    aid = f"A{n:03d}"
    host = platforms[-1]
    spec = dict(name=name.strip()[:60] or f"Agent {aid}", tech=technology, platforms=list(platforms), host=host, workload=wl, risk=risk, cap=f"CAP-{aid}", peer=peer, extras=[], purpose=purpose.strip()[:200])
    with store.tx():
        provision_agent(store, _A(store), aid, spec, state="PROPOSED", versions=(), gates=False, owner=actor["name"])
        for gid in ("GRANT-OPS", "GRANT-SCHED"):
            g = store.data("grant", gid)
            store.update("grant", gid, tools=sorted(set(g["tools"]) | {f"invoke:{aid}"}))
        store.event(actor=actor["name"], role="AGENT_OWNER", resource=aid, action="AGENT_REGISTERED", klass=klass(actor),
                    extra={"technology": TECH_LABEL[technology], "platforms": platforms, "note": "dependencies DECLARED_ONLY until observed"})
    return aid


def deploy_agent(store: Store, actor: dict, adapter, aid: str, version: str = "V1") -> str:
    if not has_role(actor, "EXEC_OPERATOR"):
        raise Denied("UNAUTHORIZED_DEPLOY", "deployment requires EXEC_OPERATOR")
    a = store.data("agent", aid)
    if a["lifecycle_state"] not in ("PILOT", "PRODUCTION"):
        raise Denied("AGENT_NOT_READY", f"state {a['lifecycle_state']}: pass validation gates first")
    vid, did = f"AV-{aid}-{version}", f"DEP-{aid}-{version}"
    if store.get("deployment", did):
        raise Denied("ALREADY_DEPLOYED", did)
    if not store.get("agent_version", vid):
        tools = store.data("grant", store.data("identity", a["identity"])["grant"])["tools"]
        store.put("agent_version", vid, {"id": vid, "agent_id": aid, "version": version, "prompt_version": f"prompt-{aid}-{version}", "state": "ACTIVE",
                                         "model_binding": "fixture-model/1 (live inference DEFERRED_NOT_AUTHORIZED)", "tool_bindings": tools})
    provision_deployment(store, _A(store), aid, did, vid, version)
    adapter.start_deployment(did)
    store.update("registry", f"REG-{aid}", status="ACTIVE", discoverable=True)
    store.event(actor=actor["name"], role="EXEC_OPERATOR", resource=did, action="DEPLOYMENT_STARTED", klass=klass(actor))
    return did

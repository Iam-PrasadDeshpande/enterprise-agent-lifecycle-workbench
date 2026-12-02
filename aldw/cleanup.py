"""Retirement completeness: explicit, verifiable cleanup items for an agent's DEDICATED components (SYNTHETIC / SIMULATED_CLEANUP).
Hooks into the existing retirement steps (D11 access, D13 artifacts, D14 registries), the D15 verification probes and the closure criteria
(C13). Shared items follow the existing last-consumer logic: the agent is DETACHED, the item is never deleted and a last consumer is only
flagged for review. Nothing here contacts AWS AgentCore, S3, Portkey or any gateway: a cleanup flips a ledger record and is labelled
SIMULATED_CLEANUP; no secret value is ever stored."""
from __future__ import annotations
from . import ops_config as C
from .store import Store

EXECUTION = "SIMULATED_CLEANUP"
# kind: (label, phase, terminal state, scope)
KINDS = {
    "CREDENTIAL_PROVIDER_ENTRY": ("AgentCore Identity credential-provider entry", "D11", "REVOKED", "AGENT_SPECIFIC"),
    "CREDENTIAL_SECRET": ("Secret in the secrets store (reference only; value never held)", "D11", "REVOKED", "AGENT_SPECIFIC"),
    "PORTKEY_KEY": ("Portkey virtual key", "D11", "CLOSED", "AGENT_SPECIFIC"),
    "PORTKEY_PROMPT_PRESET": ("Portkey prompt preset", "D13", "CLOSED", "AGENT_SPECIFIC"),
    "MEMORY_NAMESPACE": ("AgentCore Memory namespace", "D13", "PURGED", "AGENT_SPECIFIC"),
    "S3_ARTIFACT": ("S3 artifact prefix", "D13", "DELETED", "AGENT_SPECIFIC"),
    "EVAL_SUITE": ("Evaluation suite (Confident AI)", "D13", "ARCHIVED", "AGENT_SPECIFIC"),
    "GATEWAY_TARGET": ("Gateway target", "D14", "REMOVED", "AGENT_SPECIFIC"),
    "AGENT_REGISTRY_ENTRY": ("Agent registry entry", "D14", "DEREGISTERED", "AGENT_SPECIFIC"),
    "TOOL_REGISTRY_ENTRY": ("Tool registry entry", "D14", "DEREGISTERED", "AGENT_SPECIFIC"),
    "PORTKEY_MODEL_CONFIG": ("Portkey model config / preset (shared by every agent on the preset)", "D14", "DETACHED", "SHARED"),
}
TERMINAL = {"REVOKED", "CLOSED", "PURGED", "DELETED", "ARCHIVED", "REMOVED", "DEREGISTERED", "DETACHED", "RETAINED_BY_POLICY"}
LINK = {"MEMORY_NAMESPACE": "COMP-MEM-{a}", "S3_ARTIFACT": "COMP-ART-{a}", "AGENT_REGISTRY_ENTRY": "COMP-REG-{a}"}


def _id(a, k): return f"CLN-{a}-{k}"


def provision(s: Store, aid: str, spec: dict):
    preset = C.PRESET_BY_HOST[spec["host"]]
    for k, (label, phase, term, scope) in KINDS.items():
        if scope == "SHARED":
            iid = f"CLN-SHARED-{k}-{preset}"
            e = s.get("cleanup_item", iid)
            d = e["data"] if e else {"id": iid, "agent_id": None, "kind": k, "label": f"{label} - {preset}", "phase": phase, "terminal": term, "scope": "SHARED", "status": "ACTIVE",
                                     "consumers": [], "former_consumers": [], "preset": preset, "evidence_class": C.EVIDENCE_CLASS}
            d["consumers"] = sorted(set(d["consumers"]) | {aid})
            s.put("cleanup_item", iid, d) if not e else s.update("cleanup_item", iid, consumers=d["consumers"])
        else:
            s.put("cleanup_item", _id(aid, k), {"id": _id(aid, k), "agent_id": aid, "kind": k, "label": label, "phase": phase, "terminal": term, "scope": "AGENT_SPECIFIC",
                                                "status": "ACTIVE", "component": LINK.get(k, "").format(a=aid) or None, "verified": False, "evidence_class": C.EVIDENCE_CLASS})


def items(s: Store, agent: str) -> list[dict]:
    own = [i for i in s.list("cleanup_item", agent_id=agent)]
    shared = [i for i in s.list("cleanup_item", scope="SHARED") if agent in i["consumers"] or agent in i.get("former_consumers", [])]
    return sorted(own + shared, key=lambda i: (list(KINDS).index(i["kind"]), i["id"]))


def view(s: Store, agent: str) -> list[dict]:
    out = []
    for i in items(s, agent):
        st = i["status"] if i["scope"] == "AGENT_SPECIFIC" else ("ACTIVE" if agent in i["consumers"] else "DETACHED")
        out.append({"id": i["id"], "kind": i["kind"], "item": i["label"], "scope": i["scope"], "step": i["phase"], "state": st, "verified": bool(i.get("verified")) if i["scope"] == "AGENT_SPECIFIC" else st == "DETACHED",
                    "shared_with": [c for c in i.get("consumers", []) if c != agent]})
    return out


def preview(s: Store, agent: str) -> list[dict]:
    rows = []
    for v in view(s, agent):
        if v["scope"] == "SHARED":
            eff = f"DETACH only (still used by {', '.join(v['shared_with'])})" if v["shared_with"] else "LAST CONSUMER: detach, keep, review for retirement"
        else:
            eff = f"{KINDS[v['kind']][2]} at {v['step']}" if v["state"] == "ACTIVE" else f"already {v['state']}"
        rows.append({**v, "effect": eff})
    return rows


def _held(s, comp_id):
    c = s.get("component", comp_id) if comp_id else None
    return bool(c and c["data"].get("legal_hold"))


def execute(s: Store, agent: str, rid: str, phase: str, plan: dict) -> dict:
    """Run the cleanup items of one retirement step. Idempotent. SIMULATED."""
    disp = {d["component"]: d["disposition"] for d in plan.get("dispositions", [])}
    done, retained, detached = [], [], []
    for i in items(s, agent):
        if i["phase"] != phase: continue
        if i["scope"] == "SHARED":
            if agent not in i["consumers"]: continue
            rest = [c for c in i["consumers"] if c != agent]
            s.update("cleanup_item", i["id"], consumers=rest, former_consumers=sorted(set(i.get("former_consumers", [])) | {agent}), flag=None if rest else "LAST_CONSUMER_REVIEW_FOR_RETIREMENT")
            detached.append(i["id"]); res, state = "DETACHED", "DETACHED"
        elif i["status"] != "ACTIVE":
            continue
        else:
            state = i["terminal"]
            if i["kind"] == "S3_ARTIFACT" and (_held(s, i["component"]) or disp.get(i["component"]) != "ARCHIVE"):
                state = "RETAINED_BY_POLICY"                                  # legal hold or external consumer: archived/retained, never deleted
            if i["kind"] == "MEMORY_NAMESPACE" and _held(s, i["component"]): state = "RETAINED_BY_POLICY"
            s.update("cleanup_item", i["id"], status=state, cleaned_by=rid, cleaned_at=s.now().isoformat(), execution=EXECUTION)
            (retained if state == "RETAINED_BY_POLICY" else done).append(i["id"])
        s.event(op=rid, actor="retirement-engine", resource=i["id"], action=f"CLEANUP_{i['kind']}", result=state, klass="EXECUTED_LOCAL_SANDBOX",
                extra={"agent": agent, "step": phase, "execution": EXECUTION, "note": "simulated cleanup in the local ledger; no cloud / vendor system contacted", "scope": i["scope"]})
    return {"cleaned": done, "retained_by_policy": retained, "shared_detached_not_deleted": detached, "execution": EXECUTION}


def _observed(s, i, agent):
    if i["kind"] == "AGENT_REGISTRY_ENTRY":
        r = s.get("registry", f"REG-{agent}")
        if r and r["data"].get("discoverable"): return "STILL_DISCOVERABLE"
    if i["kind"] == "CREDENTIAL_PROVIDER_ENTRY":
        g = s.get("grant", s.data("identity", s.data("agent", agent)["identity"])["grant"])
        if g and g["data"]["status"] != "REVOKED": return "GRANT_STILL_ACTIVE"
    return i["status"]


def probes(s: Store, agent: str) -> list[dict]:
    """D15: verify every agent-specific item reached its terminal state; every shared item has detached the agent. One evidence record per item."""
    out = []
    for i in items(s, agent):
        if i["scope"] == "SHARED":
            ok = agent not in i["consumers"]; obs = "DETACHED" if ok else "STILL_CONSUMER"; exp = "DETACHED"
        else:
            obs = _observed(s, i, agent); exp = i["terminal"] if i["status"] != "RETAINED_BY_POLICY" else "RETAINED_BY_POLICY"
            ok = obs in TERMINAL and obs == i["status"]
            s.update("cleanup_item", i["id"], verified=ok)
        s.event(actor="retirement-engine", resource=i["id"], action=f"CLEANUP_VERIFIED_{i['kind']}", result="PASS" if ok else "FAIL", klass="EXECUTED_LOCAL_SANDBOX",
                extra={"agent": agent, "expected": exp, "observed": obs, "execution": EXECUTION})
        out.append({"path": f"CLEANUP:{i['kind']}:{i['id']}", "expected": exp, "observed": obs, "pass": ok})
    return out


def residual(s: Store, agent: str) -> list[dict]:
    """Closure C13: any agent-specific item not in a terminal+verified state, or a shared item still listing the retired agent."""
    bad = [{"id": i["id"], "kind": i["kind"], "problem": f"state {i['status']}" if i["status"] not in TERMINAL else "not verified"}
           for i in s.list("cleanup_item", agent_id=agent) if i["status"] not in TERMINAL or not i.get("verified")]
    bad += [{"id": i["id"], "kind": i["kind"], "problem": "retired agent still listed as consumer"} for i in s.list("cleanup_item", scope="SHARED") if agent in i["consumers"]]
    return bad

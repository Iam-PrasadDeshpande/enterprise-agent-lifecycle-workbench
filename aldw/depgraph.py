"""Typed dependency graph: traversal, impact, cycles/SCC, shared-asset analysis, orphan detection,
environment-boundary validation, declared-vs-observed reconciliation and completeness assessment.
Zero known consumers NEVER implies zero actual consumers; completeness is always scoped."""
from __future__ import annotations
import hashlib
import networkx as nx
from .domain import Denied
from .store import Store, canon

RELS = ["CONSUMES", "INVOKES", "HOSTED_ON", "AUTHENTICATES_AS", "AUTHORIZED_BY", "READS_FROM", "WRITES_TO",
        "SCHEDULED_BY", "ROUTED_THROUGH", "STORES_STATE_IN", "REGISTERED_IN", "DEPENDS_ON", "SUPERSEDES"]
ACTIVE = ("ACTIVE", "SUSPENDED")     # suspended-but-retained consumers stay in the analysis (AC16)


def register(store: Store, actor: str, src, rel, tgt, *, strength="STRONG", env="PROD-SANDBOX", version_scope="*",
             declaration="OWNER_DECLARATION", observation="NONE", verification="DECLARED_ONLY", owner=None, evidence="-", dep_id=None, observed_fact=False):
    if rel not in RELS: raise Denied("BAD_RELATIONSHIP", rel)
    for r in (src, tgt):
        o = None if observed_fact else store.lock_owner(r)
        if o: raise Denied("RESOURCE_LOCKED", f"{r} is under decommissioning lock {o}; reassessment required")
    did = dep_id or "DX-" + hashlib.sha1(f"{src}|{rel}|{tgt}".encode()).hexdigest()[:10]
    now = store.now().isoformat()
    store.put("dependency", did, {"id": did, "dependency_id": did, "source_resource_id": src, "target_resource_id": tgt,
              "relationship_type": rel, "environment": env, "version_scope": version_scope, "dependency_strength": strength,
              "declaration_source": declaration, "observation_source": observation, "first_observed_at": now,
              "last_observed_at": now if observation != "NONE" else None, "verification_state": verification,
              "relationship_owner": owner or actor, "lifecycle_state": "ACTIVE", "evidence_reference": evidence})
    store.event(actor=actor, resource=did, action="REGISTER_DEPENDENCY", extra={"src": src, "rel": rel, "tgt": tgt}, klass="SYNTHETIC_FIXTURE")
    return did

def edges(store, include_ended=False):
    return [d for d in store.list("dependency") if include_ended or d["lifecycle_state"] in ACTIVE]

def graph(store) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for d in edges(store):
        g.add_edge(d["source_resource_id"], d["target_resource_id"], key=d["id"], rel=d["relationship_type"], dep=d)
    return g

def owner_agent(store, res):
    """Map a resource id to the agent it belongs to (agent/deployment/dedicated component), else None."""
    if store.get("agent", res): return res
    d = store.get("deployment", res)
    if d: return d["data"]["agent_id"]
    c = store.get("component", res)
    if c and c["data"].get("owner_agent"): return c["data"]["owner_agent"]
    return None

def forward(store, res): g = graph(store); return sorted(nx.descendants(g, res)) if res in g else []
def reverse(store, res): g = graph(store); return sorted(nx.ancestors(g, res)) if res in g else []
def direct_consumers(store, res): return sorted({d["source_resource_id"] for d in edges(store) if d["target_resource_id"] == res})

def cycles(store):
    g = nx.DiGraph(graph(store))
    return [c for c in nx.simple_cycles(g)]

def sccs(store):
    return [sorted(s) for s in nx.strongly_connected_components(nx.DiGraph(graph(store))) if len(s) > 1]

def shared_analysis(store):
    """Observed consumer breadth vs declared ownership (ownership is DECLARED, never derived from counts)."""
    out = []
    for c in store.list("component"):
        owners = {owner_agent(store, s) or s for s in direct_consumers(store, c["id"])} - {owner_agent(store, c["id"])}
        agents_ext = {o for o in owners if o}
        flag = None
        if c["ownership_classification"] == "DEDICATED" and agents_ext: flag = "DECLARED_DEDICATED_BUT_HAS_OTHER_CONSUMERS"
        if c["ownership_classification"] == "UNKNOWN": flag = "OWNERSHIP_UNKNOWN"
        out.append({"component": c["id"], "declared": c["ownership_classification"], "consumers": sorted(agents_ext), "flag": flag})
    return out

def orphans(store):
    g = graph(store)
    return [c["id"] for c in store.list("component") if c["ownership_classification"] != "EXTERNAL"
            and c["id"] not in g and c["lifecycle_state"] == "ACTIVE"]

def env_violations(store):
    envs = {}
    for k in ("component", "deployment"):
        for o in store.list(k): envs[o["id"]] = o.get("environment") or o.get("env")
    return [d["id"] for d in edges(store) if envs.get(d["source_resource_id"]) and envs.get(d["target_resource_id"])
            and envs[d["source_resource_id"]] != envs[d["target_resource_id"]]]

def snapshot_hash(store, resources=None):
    """Stable fingerprint of dependency evidence touching `resources` (excludes timestamps/versions;
    verification collapsed to OK/BAD so benign reconciliation does not invalidate plans)."""
    bad = ("UNKNOWN", "OBSERVED_ONLY", "CONFLICTING")
    es = sorted((d["id"], d["source_resource_id"], d["target_resource_id"], d["relationship_type"], d["lifecycle_state"],
                 "BAD" if d["verification_state"] in bad else "OK") for d in edges(store)
                if resources is None or d["source_resource_id"] in resources or d["target_resource_id"] in resources)
    return hashlib.sha256(canon(es).encode()).hexdigest()

# ---- declared vs observed ----------------------------------------------------------------------
def _res_of_identity(store, ident):
    i = store.get("identity", ident)
    if i and i["data"].get("platform"): return None
    return (i["data"].get("agent_id") or i["data"].get("owner_resource")) if i else None

def observed_pairs(store):
    """Observed (source_resource, target_resource) pairs derived from ALLOWED runtime observations."""
    pairs = {}
    for o in store.observations():
        if "ALLOW" not in o["outcome"]: continue
        src = _res_of_identity(store, o["caller"])
        if not src: continue
        if o["tool"].startswith("invoke:"): tgt = o["tool"].split(":", 1)[1]
        elif o["outcome"].endswith(("MCP-TOOL", "INPROC-TOOL")): tgt = "COMP-MCP"
        else: continue
        if src == tgt: continue
        sg = store.get("agent", src)
        if sg and sg["data"]["lifecycle_state"] == "RETIRED":      # historical use by a retired agent is evidence of the past, not a live dependency
            continue
        tg = store.get("agent", tgt)
        if tg and tg["data"]["lifecycle_state"] == "RETIRED":      # a call that cannot reach a retired agent is a stale caller, not a live dependency
            continue
        pairs[(src, tgt)] = o["at"]
    return pairs

def reconcile(store: Store, actor="system"):
    """Compare declared edges with observations. Undeclared observed edges are registered OBSERVED_ONLY
    (which makes completeness UNKNOWN until an owner resolves them). Declared-unobserved edges stay DECLARED/VERIFIED
    (absence of observation cannot prove absence of dependency)."""
    obs = observed_pairs(store); decl = {}
    for d in edges(store):
        decl.setdefault((d["source_resource_id"], d["target_resource_id"]), []).append(d)
    undeclared = []
    for (s, t), at in obs.items():
        matches = [d for d in decl.get((s, t), []) if d["relationship_type"] in ("CONSUMES", "INVOKES")]
        if not matches and not decl.get((s, t)):
            rel = "INVOKES" if store.get("agent", t) else "CONSUMES"
            did = register(store, actor, s, rel, t, strength="UNKNOWN", declaration="NONE", observation="RUNTIME_OBSERVATION",
                           verification="OBSERVED_ONLY", owner="UNASSIGNED", evidence="obs", observed_fact=True)
            undeclared.append(did)
        else:
            for d in matches or decl.get((s, t), []):
                if d["observation_source"] == "NONE" or d["last_observed_at"] != at:
                    d2 = store.data("dependency", d["id"]); d2.update(observation_source="RUNTIME_OBSERVATION", last_observed_at=at)
                    if d2["verification_state"] == "DECLARED_ONLY": d2["verification_state"] = "VERIFIED"
                    store.put("dependency", d["id"], {k: v for k, v in d2.items() if k != "_v"})
    unobserved = [d["id"] for d in edges(store) if (d["source_resource_id"], d["target_resource_id"]) not in obs
                  and d["relationship_type"] in ("CONSUMES", "INVOKES")]
    store.set_meta("last_reconcile", store.now().isoformat())
    store.event(actor=actor, action="RECONCILE_DEPENDENCIES", result="OK", extra={"undeclared_registered": undeclared, "declared_unobserved": len(unobserved)})
    return {"undeclared_registered": undeclared, "declared_unobserved": unobserved}

def completeness(store: Store, scope: set[str]):
    """Bounded-scope completeness. Returns (state, reasons)."""
    reasons, st = [], "VERIFIED_WITHIN_SCOPE"
    rank = {"VERIFIED_WITHIN_SCOPE": 0, "PARTIALLY_VERIFIED": 1, "STALE": 2, "CONFLICTING": 3, "UNKNOWN": 4}
    def bump(s, why):
        nonlocal st
        reasons.append(why)
        if rank[s] > rank[st]: st = s
    rec = store.meta("last_reconcile")
    if not rec: bump("STALE", "no dependency reconciliation performed")
    for d in edges(store):
        if d["source_resource_id"] in scope or d["target_resource_id"] in scope:
            v = d["verification_state"]
            if v in ("UNKNOWN", "OBSERVED_ONLY"): bump("UNKNOWN", f"{d['id']} {v} ({d['source_resource_id']}->{d['target_resource_id']})")
            elif v == "CONFLICTING": bump("CONFLICTING", d["id"])
            elif v == "DECLARED_ONLY": bump("PARTIALLY_VERIFIED", f"{d['id']} declared only")
    for c in store.list("component"):
        if c["id"] in scope and c["ownership_classification"] == "UNKNOWN": bump("UNKNOWN", f"{c['id']} ownership unknown")
    return st, reasons

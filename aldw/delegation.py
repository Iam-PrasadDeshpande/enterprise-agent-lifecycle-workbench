"""Delegation-chain audit (agent-to-agent INVOKES chains): who can reach whom through this agent, which permissions are inherited through the
chain (permission creep), and chains deeper than one hop that nobody monitors. Read-only over the dependency graph and grants; the closure
criterion C14 requires that no active chain through a retired agent remains."""
from __future__ import annotations
from . import depgraph as dg


def _calls(s):
    return [(d["source_resource_id"], d["target_resource_id"]) for d in dg.edges(s) if d["relationship_type"] == "INVOKES"
            and s.get("agent", d["source_resource_id"]) and s.get("agent", d["target_resource_id"])]


def tools_of(s, agent: str) -> set:
    a = s.data("agent", agent); g = s.get("grant", s.data("identity", a["identity"])["grant"])
    return {t for t in g["data"]["tools"] if not t.startswith("invoke:")} if g and g["data"]["status"] == "ACTIVE" else set()


def _walk(edges, start, forward=True):
    out, frontier, depth = [], [(start, [start])], 0
    seen = {start}
    while frontier:
        depth += 1
        nxt = []
        for node, path in frontier:
            for a, b in edges:
                src, dst = (a, b) if forward else (b, a)
                if src == node and dst not in seen:
                    seen.add(dst); out.append({"agent": dst, "depth": depth, "path": path + [dst]}); nxt.append((dst, path + [dst]))
        frontier = nxt
    return out


def audit(s, agent: str) -> dict:
    e = _calls(s)
    up, down = _walk(e, agent, forward=False), _walk(e, agent, forward=True)
    own = tools_of(s, agent)
    creep = []
    for u in up:                                         # callers inherit what this agent can do beyond their own grant
        extra = sorted(own - tools_of(s, u["agent"]))
        if extra:
            creep.append({"caller": u["agent"], "via": agent, "depth": u["depth"], "inherited_tools": extra})
    return {"agent": agent, "upstream_callers": up, "downstream_callees": down, "inherited_reach": creep,
            "unmonitored_chains": [x for x in up + down if x["depth"] >= 2], "evidence_class": "SYNTHETIC_FIXTURE",
            "note": "from the declared INVOKES dependency graph; delegation at runtime is not observed in this prototype"}


def residual(s, agent: str) -> list[dict]:
    """Active agent-to-agent chains still touching a retired agent (should be none after D14)."""
    return [{"caller": a, "callee": b} for a, b in _calls(s) if agent in (a, b)]

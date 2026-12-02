"""Governance advisor = DETERMINISTIC orchestrator over a typed, READ-ONLY tool layer.
Pattern: question -> intent -> plan of typed tool calls -> trace -> answer. It never mutates anything ("AI proposes, human approves"):
write intents are answered with the read-only impact and a pointer to the governed journey stage. A live LLM planner could replace
`plan_for` later (DEFERRED_NOT_AUTHORIZED); the tool contract and refusal rules would stay the same."""
from __future__ import annotations
import re
from . import depgraph as dg, estate, retire as R, scenarios, signals as SG, ops as OPS
from .store import Store

WRITE_WORDS = re.compile(r"\b(retire|decommission|revoke|delete|remove|stop|shut ?down|approve|execute|run the retirement|purge|disable)\b", re.I)
PLATFORM_WORDS = {"sap": "PLT-SAP", "salesforce": "PLT-SFDC", "sfdc": "PLT-SFDC", "aws": "PLT-AWS", "amazon": "PLT-AWS", "gcp": "PLT-GCP", "google": "PLT-GCP",
                  "ai foundation": "PLT-AIF", "foundation": "PLT-AIF", "custom": "PLT-AIF"}


# ---- typed tool layer (all effect=READ) ------------------------------------------------------------------
def t_list_agents(s, **_):
    return [{"id": a["id"], "name": a["agent_name"], "technology": a["technology"], "platforms": a["platforms"], "state": a["lifecycle_state"]} for a in s.list("agent")]

def t_footprint(s, agent_id, **_): return estate.footprint(s, agent_id)

def t_impact(s, scope, target, **_):
    p = R.build_plan(s, scope, target)
    return {"blockers": p["blockers"], "completeness": p["completeness"]["state"], "upstream_consumers": p["upstream_consumers"], "dispositions": p["dispositions"],
            "required_roles": p["required_roles"], "open_obligations": p["open_obligations"]}

def t_platform_agents(s, platform, **_):
    return {"platform": platform, "agents": [a["id"] for a in s.list("agent") if platform in a["platforms"] and a["lifecycle_state"] != "RETIRED"],
            "credential": estate.PLATFORMS[platform]["cred"], "host": estate.PLATFORMS[platform]["host"]}

def t_component_consumers(s, component, **_):
    src = dg.direct_consumers(s, component)
    return {"component": component, "consumers": sorted({dg.owner_agent(s, x) or x for x in src}), "ownership": s.data("component", component)["ownership_classification"]}

def t_last_consumers(s, **_):
    out = []
    for a in s.list("agent"):
        if a["lifecycle_state"] == "RETIRED":
            continue
        fp = estate.footprint(s, a["id"])
        for sh in fp["shared"]:
            if not sh["other_consumers"]:
                out.append({"agent": a["id"], "component": sh["id"]})
    return out

def t_scenarios(s, **_): return scenarios.CATALOG

def t_signals(s, types=None, **_):
    return [x for x in SG.evaluate(s) if not types or x["type"] in types]

def t_portfolio(s, **_): return OPS.portfolio(s)

TOOLS = {"ops.signals": ("Lifecycle signals (recommendations with evidence; read-only)", t_signals), "ops.portfolio": ("Portfolio economics (synthetic telemetry)", t_portfolio),
         "estate.list_agents": ("List agents with technology/platform/state", t_list_agents), "estate.footprint": ("Dedicated vs shared components and dependants of an agent", t_footprint),
         "impact.preview": ("Read-only what-if retirement plan (no side effects)", t_impact), "platform.agents": ("Agents running on or using a platform", t_platform_agents),
         "component.consumers": ("Who consumes a component", t_component_consumers), "estate.last_consumers": ("Agents that are the last known consumer of a shared component", t_last_consumers),
         "scenario.catalog": ("Hands-on simulations available", t_scenarios)}
TOOL_SPEC = [{"name": n, "description": d, "effect": "READ"} for n, (d, _f) in TOOLS.items()]


def _agent_ids(s, q):
    ids = [m.upper() for m in re.findall(r"\bA\d{3}\b", q, re.I)]
    for a in s.list("agent"):
        if a["agent_name"].lower() in q.lower() and a["id"] not in ids:
            ids.append(a["id"])
    return [i for i in ids if s.get("agent", i)]


def plan_for(s: Store, q: str) -> dict:
    ql = q.lower(); ids = _agent_ids(s, q)
    plats = sorted({v for k, v in PLATFORM_WORDS.items() if re.search(rf"\b{re.escape(k)}\b", ql)})
    write = bool(WRITE_WORDS.search(q))
    if re.search(r"retirement candidate|deprecat|low usage|unused|underused", ql) and not ids:
        return {"intent": "RETIREMENT_CANDIDATES", "steps": [("ops.signals", {"types": ["DEPRECATION_CANDIDATE"]})], "write": write, "next": {"space": "operate", "stage": None}}
    if re.search(r"budget|overspend|cost overrun|breach", ql) and not ids:
        return {"intent": "BUDGET_BREACH", "steps": [("ops.signals", {"types": ["BUDGET_ALERT"]}), ("ops.portfolio", {})], "write": write, "next": {"space": "operate", "stage": None}}
    if re.search(r"end[- ]of[- ]life|\beol\b|model preset|sunset", ql) and not ids:
        return {"intent": "MODEL_EOL", "steps": [("ops.signals", {"types": ["MODEL_EOL"]})], "write": write, "next": {"space": "operate", "stage": None}}
    if ids and (write or "what happens" in ql or "impact" in ql or "shared" in ql or "depend" in ql or "retir" in ql):
        a = ids[0]
        return {"intent": "AGENT_RETIREMENT_IMPACT", "steps": [("estate.footprint", {"agent_id": a}), ("impact.preview", {"scope": "AGENT", "target": a})], "agent": a, "write": write,
                "next": {"space": "journey", "stage": 1, "agent": a}}
    if "last consumer" in ql or "orphan" in ql or "no remaining" in ql or "zero consumer" in ql:
        return {"intent": "LAST_CONSUMERS", "steps": [("estate.last_consumers", {})], "write": write, "next": {"space": "architecture", "stage": None}}
    if "hybrid" in ql:
        return {"intent": "HYBRID_AGENTS", "steps": [("estate.list_agents", {})], "filter": "HYBRID", "write": write, "next": {"space": "architecture", "stage": None}}
    if plats and ("credential" in ql or "shared" in ql or "blast" in ql or "retire" in ql or "decommission" in ql):
        p = plats[0]
        return {"intent": "PLATFORM_SHARED_CREDENTIAL", "steps": [("component.consumers", {"component": estate.PLATFORMS[p]["cred"]}), ("impact.preview", {"scope": "COMPONENT", "target": estate.PLATFORMS[p]["cred"]})],
                "platform": p, "write": write, "next": {"space": "architecture", "stage": None}}
    if plats:
        return {"intent": "PLATFORM_AGENTS", "steps": [("platform.agents", {"platform": plats[0]})], "platform": plats[0], "write": write, "next": {"space": "build", "stage": None}}
    if "scenario" in ql or "simulat" in ql or "hands" in ql or "try" in ql:
        return {"intent": "SCENARIOS", "steps": [("scenario.catalog", {})], "write": write, "next": {"space": "operate", "stage": None}}
    return {"intent": "ESTATE_OVERVIEW", "steps": [("estate.list_agents", {})], "write": write, "next": {"space": "home", "stage": None}}


def ask(s: Store, question: str) -> dict:
    q = (question or "").strip()[:300]
    plan = plan_for(s, q)
    trace, results = [], []
    for name, args in plan["steps"]:
        res = TOOLS[name][1](s, **args)           # every tool is READ-only; there is no write tool in this registry
        results.append(res)
        trace.append({"tool": name, "args": args, "effect": "READ", "summary": _summ(res)})
    ans = _answer(s, plan, results)
    refused = None
    if plan["write"]:
        refused = ("This assistant is read-only. It will NOT retire, revoke, stop, approve or delete anything. Use the governed journey (stage 2 Plan & approve onward), "
                   "where approvals, locks, verification and an independent closure are enforced server-side.")
    return {"question": q, "intent": plan["intent"], "planner": "DETERMINISTIC planner (live LLM planner DEFERRED_NOT_AUTHORIZED)", "plan": [{"step": i + 1, "tool": t, "args": a} for i, (t, a) in enumerate(plan["steps"])],
            "trace": trace, "answer": ans, "refused_writes": refused, "next": plan["next"], "evidence_class": "EXECUTED_LOCAL_SANDBOX"}


def _summ(r):
    if isinstance(r, list): return f"{len(r)} rows"
    if isinstance(r, dict): return ", ".join(f"{k}={len(v) if isinstance(v, (list, dict)) else v}" for k, v in list(r.items())[:6])
    return str(r)[:80]


def _answer(s, plan, res):
    i = plan["intent"]
    if i == "AGENT_RETIREMENT_IMPACT":
        fp, imp = res
        shared_keep = [x for x in fp["shared"] if x["other_consumers"]]
        last = [x for x in fp["shared"] if not x["other_consumers"]]
        lines = [f"**{fp['agent']} · {fp['name']}** ({fp['technology_label']}; platforms: {', '.join(fp['platforms'])}; hosted on {fp['host_platform']}).",
                 f"- **Dedicated ({len(fp['dedicated'])})** go with the agent: disabled / revoked / archived per disposition.",
                 f"- **Shared ({len(fp['shared'])})**: {len(shared_keep)} stay because other consumers remain" + (f"; **{len(last)} would lose their last known consumer** ({', '.join(x['id'] for x in last[:4])}) → candidate for separate component retirement, not auto-deleted." if last else "."),
                 f"- **Who depends on it:** {', '.join(sorted({x['source'] for x in fp['inbound_consumers']})) or 'no inbound consumers'}.",
                 f"- **Dependency completeness:** {imp['completeness']}. **Approvals needed:** {', '.join(imp['required_roles'])}."]
        if imp["blockers"]:
            lines.append("- **Blocked until resolved:** " + "; ".join(f"{b['code']} ({b.get('detail', '')})" for b in imp["blockers"][:4]))
        else:
            lines.append("- **No blockers** at this moment.")
        return "\n".join(lines)
    if i == "RETIREMENT_CANDIDATES":
        rows = res[0]
        return ("Retirement (deprecation) candidates - **recommendations only**; a human must propose DEPRECATED through the lifecycle gates:\n" +
                ("\n".join(f"- **{x['agent']}**: " + "; ".join(x["reasons"]) for x in rows) if rows else "- none under the current thresholds."))
    if i == "BUDGET_BREACH":
        rows, port = res
        names = {r["id"]: r for r in port["rows"]}
        return ("Agents at or above their budget alert threshold:\n" + ("\n".join(f"- **{x['agent']}** ({names[x['agent']]['name']}): " + "; ".join(x["reasons"]) for x in rows) if rows else "- none."))
    if i == "MODEL_EOL":
        rows = res[0]
        return ("Agents depending on a model preset that reaches end-of-life inside the horizon (found through the dependency graph):\n" +
                ("\n".join(f"- **{x['agent']}**: {x['reasons'][0]} -> {x['recommendation']}" for x in rows) if rows else "- none."))
    if i == "LAST_CONSUMERS":
        rows = res[0]
        return "Agents that are the last known consumer of a shared component:\n" + ("\n".join(f"- {r['agent']} → {r['component']}" for r in rows) if rows else "- none (every shared component has at least one other consumer).")
    if i == "HYBRID_AGENTS":
        rows = [a for a in res[0] if a["technology"].startswith("HYBRID")]
        return "Hybrid agents share credentials of two platforms:\n" + "\n".join(f"- {a['id']} {a['name']} ({', '.join(a['platforms'])}) [{a['state']}]" for a in rows)
    if i == "PLATFORM_SHARED_CREDENTIAL":
        cons, imp = res
        agents = [c for c in cons["consumers"] if s.get("agent", c)]
        return (f"Shared credential **{estate.PLATFORMS[plan['platform']]['cred']}** is consumed by **{len(agents)} agents** ({', '.join(agents)}). "
                f"Retiring it now is **{'BLOCKED' if imp['blockers'] else 'possible'}** - ownership is declared SHARED, so it can only be decommissioned through its own component retirement once consumers are gone.")
    if i == "PLATFORM_AGENTS":
        r = res[0]
        return f"Agents using **{estate.PLATFORMS[r['platform']]['name']}**: {', '.join(r['agents']) or 'none'}. Shared credential: `{r['credential']}`; shared host: `{r['host']}`."
    if i == "SCENARIOS":
        return "Hands-on simulations:\n" + "\n".join(f"- `{k}` — {v}" for k, v in res[0].items())
    rows = res[0]
    by = {}
    for a in rows: by.setdefault(a["technology"], []).append(a["id"])
    return f"The estate has **{len(rows)} agents**: " + "; ".join(f"{estate.TECH_LABEL[k]} ({', '.join(v)})" for k, v in by.items())

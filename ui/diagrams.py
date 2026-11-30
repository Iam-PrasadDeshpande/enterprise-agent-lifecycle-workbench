"""Graphviz builders for the cockpit. All diagrams are generated from live API data (never hand-drawn per agent)."""
from content import PLATFORM_COLOR, LANES

OP_COLOR = {"ACTIVE": "#2e7d32", "DISABLED": "#b26a00", "REVOKED": "#b3261e", "ARCHIVED": "#6b7785", "RETAINED": "#1565c0", "DECOMMISSIONED": "#424242"}
STATE_COLOR = {"PRODUCTION": "#2e7d32", "PILOT": "#1565c0", "PROPOSED": "#6b7785", "IN_DEVELOPMENT": "#6b7785", "VALIDATING": "#6b7785", "DEPRECATED": "#b26a00",
               "RETIREMENT_IN_PROGRESS": "#b26a00", "RETIRED": "#424242"}
H = 'fontname="Helvetica"'


def _q(s): return str(s).replace('"', "'")


def landscape(estate, selected=None, fp=None):
    """Capability -> Agents (by technology) -> Platforms -> Shared credentials/hosts; selected agent path highlighted."""
    plats = {p["id"]: p for p in estate["platforms"]}
    sel_plats = set(next((a["platforms"] for a in estate["agents"] if a["id"] == selected), []))
    out = [f'digraph G {{ rankdir=LR; nodesep=0.12; ranksep=0.9; compound=true; node[shape=box,style="rounded,filled",{H},fontsize=10,margin="0.10,0.05"]; edge[fontsize=8,{H},color="#b8c2cc"];']
    techs = {}
    for a in estate["agents"]: techs.setdefault(a["technology"], []).append(a)
    out.append('subgraph cluster_agents { label="AGENTS (logical)"; labeljust=l; fontsize=11; color="#d5dde8"; style="rounded"; ')
    for t, ags in techs.items():
        out.append(f'subgraph "cluster_{t}" {{ label="{_q(t.replace("_", " ").title())}"; fontsize=9; color="#e3e9f0"; style="rounded,dashed"; ')
        for a in ags:
            hl = a["id"] == selected
            col = STATE_COLOR.get(a["state"], "#6b7785")
            out.append(f'"{a["id"]}" [label="{a["id"]} {_q(a["name"][:24])}",fillcolor="{col if hl else "#f3f6fa"}",fontcolor="{"white" if hl else "#1b2733"}",color="{col}",penwidth={3 if hl else 1}];')
        out.append("}")
    out.append("}")
    out.append('subgraph cluster_plat { label="PLATFORMS"; labeljust=l; fontsize=11; color="#d5dde8"; style="rounded"; ')
    for pid, p in plats.items():
        c = PLATFORM_COLOR[pid]; on = pid in sel_plats
        out.append(f'"{pid}" [label="{_q(p["name"])}\\n{len(p["agents"])} agents",fillcolor="{c}",fontcolor="white",penwidth={3 if on else 1},color="{"#000000" if on else c}"];')
    out.append("}")
    out.append('subgraph cluster_shared { label="SHARED PLATFORM COMPONENTS"; labeljust=l; fontsize=11; color="#d5dde8"; style="rounded"; ')
    for pid, p in plats.items():
        out.append(f'"{p["cred"]}" [label="credential\\n{p["cred"].replace("COMP-CRED-", "")}",fillcolor="{"#fff4d6" if pid in sel_plats else "#fafafa"}",color="{PLATFORM_COLOR[pid]}"];')
    out.append('"COMP-MCP" [label="MCP gateway\\n(shared)",fillcolor="#eef3f9"]; "COMP-MODELPROV" [label="model provider\\n(shared)",fillcolor="#eef3f9"];')
    out.append("}")
    for a in estate["agents"]:
        hl = a["id"] == selected
        for pid in a["platforms"]:
            out.append(f'"{a["id"]}" -> "{pid}" [color="{PLATFORM_COLOR[pid] if hl else "#d5dde8"}",penwidth={2.5 if hl else 0.7}];')
        if hl:
            out.append(f'"{a["id"]}" -> "COMP-MCP" [color="#1565c0",penwidth=2]; "{a["id"]}" -> "COMP-MODELPROV" [color="#1565c0",penwidth=2];')
            if a.get("peer"): out.append(f'"{a["id"]}" -> "{a["peer"]}" [label="invokes",color="#c62828",penwidth=2,style=dashed];')
        elif a.get("peer"):
            out.append(f'"{a["id"]}" -> "{a["peer"]}" [color="#e6b8b8",style=dashed,constraint=false];')
    for pid, p in plats.items():
        out.append(f'"{pid}" -> "{p["cred"]}" [color="{PLATFORM_COLOR[pid]}"{",penwidth=2.5" if pid in sel_plats else ""}];')
    out.append("}")
    return "\n".join(out)


def footprint(fp, plan=None):
    """Left: inbound dependants; centre: agent; right-top: dedicated; right-bottom: shared (retained vs last consumer)."""
    a = fp["agent"]
    disp = {d["component"]: d["disposition"] for d in (plan or {}).get("dispositions", [])}
    out = [f'digraph G {{ rankdir=LR; nodesep=0.15; ranksep=1.0; node[shape=box,style="rounded,filled",{H},fontsize=10]; edge[fontsize=8,{H}];']
    out.append(f'"{a}" [label="{a}\\n{_q(fp["name"][:26])}\\n{fp["technology_label"]}",fillcolor="{STATE_COLOR.get(fp["state"], "#6b7785")}",fontcolor="white",penwidth=2];')
    for i, c in enumerate(fp["inbound_consumers"][:8]):
        out.append(f'"in{i}" [label="{c["source"]}\\n({c["relationship"]})",fillcolor="#fde7e7",color="#c62828"]; "in{i}" -> "{a}" [color="#c62828",label="depends on"];')
    out.append('subgraph cluster_d { label="DEDICATED - retired with the agent"; fontsize=10; color="#2e7d32"; style="rounded"; ')
    for c in fp["dedicated"]:
        d = disp.get(c["id"])
        out.append(f'"{c["id"]}" [label="{_q(c["name"][:30])}\\n{c["type"]}{chr(92) + "n-> " + d if d else ""}",fillcolor="{OP_COLOR.get(c["operational"], "#e8f5e9") if c["operational"] != "ACTIVE" else "#e8f5e9"}"{",fontcolor=white" if c["operational"] not in ("ACTIVE", None) else ""}];')
        out.append(f'"{a}" -> "{c["id"]}" [color="#2e7d32"];')
    out.append("}")
    out.append('subgraph cluster_s { label="SHARED - detached, NOT deleted"; fontsize=10; color="#1565c0"; style="rounded"; ')
    for s in fp["shared"]:
        last = not s["other_consumers"]
        col = "#fff4d6" if last else "#e3f0fb"
        pc = PLATFORM_COLOR.get(s["platform"], "#1565c0")
        out.append(f'"{s["id"]}" [label="{_q(s["name"][:32])}\\n{len(s["other_consumers"])} other consumer(s)",fillcolor="{col}",color="{"#e08a00" if last else pc}",penwidth={2.5 if last else 1.2}];')
        out.append(f'"{a}" -> "{s["id"]}" [color="{pc}",style=dashed];')
    out.append("}")
    out.append("}")
    return "\n".join(out)


def lanes(active=None, platform_hint=None):
    """The layered architecture; `active` lane is highlighted (used by the live-run replay)."""
    out = [f'digraph G {{ rankdir=LR; nodesep=0.25; ranksep=0.5; node[shape=box,style="rounded,filled",{H},fontsize=11,width=1.5,height=0.9]; edge[color="#9aa7b4"];']
    for i, l in enumerate(LANES):
        on = l == active
        out.append(f'L{i} [label="{l}",fillcolor="{"#1f4e79" if on else "#eef3f9"}",fontcolor="{"white" if on else "#1b2733"}",penwidth={3 if on else 1},color="{"#0b2a4a" if on else "#b8c2cc"}"];')
        if i: out.append(f"L{i-1} -> L{i};")
    out.append("}")
    return "\n".join(out)


def flow(states_by_lane=None):
    """Static request-flow diagram of the suite (used on the Complete architecture page)."""
    return f'''digraph G {{ rankdir=LR; nodesep=0.25; ranksep=0.6; node[shape=box,style="rounded,filled",{H},fontsize=10,fillcolor="#eef3f9"]; edge[fontsize=8,{H},color="#6b7785"];
 subgraph cluster_suite {{ label="ALDW AGENT-LIFECYCLE SUITE"; color="#1f4e79"; fontsize=11;
  UI [label="Cockpit UI\\nhome - journey - build - operate"]; ADV [label="Governance advisor\\ndeterministic, read-only"]; API [label="Control-plane API\\nroles, state machines"]; ENG [label="Retirement engine\\nD01-D18, persisted steps"];
  TOOLS [label="Typed read tools\\nfootprint, impact, consumers"]; EV [label="Evidence store\\nhash-chained events"]; }}
 subgraph cluster_run {{ label="RUNTIME (LOCAL SANDBOX)"; color="#2e7d32"; fontsize=11;
  GW [label="Gateway\\nlifecycle admission"]; WK [label="Worker processes\\n1 per deployment"]; MCP [label="Shared MCP server\\ntool-level authorization"]; }}
 subgraph cluster_plat {{ label="PLATFORMS (MODELLED)"; color="#e8710a"; fontsize=11;
  SAP [label="SAP BTP / Joule"]; SF [label="Salesforce"]; AIF [label="AI Foundation"]; AWS [label="AWS AgentCore"]; GCP [label="Google Vertex"]; }}
 UI -> ADV -> TOOLS; UI -> API -> ENG; ENG -> EV; API -> EV; TOOLS -> API [style=dashed,label="read"]; ENG -> GW [label="close admission"]; GW -> WK -> MCP; ENG -> WK [label="stop/verify"];
 MCP -> SAP; MCP -> SF; MCP -> AIF; MCP -> AWS; MCP -> GCP; }}'''


def lane_for(action):
    a = action or ""
    if a.startswith("TRANSITION") or a.startswith("GATE") or a in ("AGENT_REGISTERED", "EMERGENCY_SUSPEND", "RESUME_FROM_SUSPENSION"): return "Control plane"
    if a.startswith(("RETIREMENT_REQUESTED", "PLAN_GENERATED", "DRY_RUN", "APPROVAL", "EXECUTION")) or a.endswith((":INTENT",)) and a[:3] in ("D01", "D02", "D03", "D04", "D05", "D06", "D07"): return "Retirement engine"
    if a.startswith(("D08",)): return "Gateway & admission"
    if a.startswith(("D09", "D12")): return "Agent runtime"
    if a.startswith(("D11",)): return "Credentials & data"
    if a.startswith(("D13", "D14", "OBLIGATION", "D10")): return "Credentials & data"
    if a.startswith(("D15", "D16")): return "MCP tool layer"
    if a.startswith("EXECUTE_WORKLOAD"): return "MCP tool layer"
    if a.startswith(("CLOSURE", "D17", "D18", "WORLD", "REGISTER_DEPENDENCY", "RECONCILE")): return "Evidence"
    if a.startswith("D0"): return "Retirement engine"
    if a.startswith("RESTORED"): return "Platforms"
    return "Evidence"

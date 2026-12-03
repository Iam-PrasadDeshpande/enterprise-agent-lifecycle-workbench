"""Graphviz builders for the cockpit. All diagrams are generated from live API data (never hand-drawn per agent).

Design system (every diagram uses it, and every diagram is shown with a legend):
  * BOUNDARIES are clusters with ONE style per kind: control plane (solid blue), runtime sandbox (solid green), modelled platforms (DASHED amber, 'not live'),
    shared components (solid blue-grey), dedicated components (solid green), actors outside the system (dashed grey).
  * Every boundary carries a two-line label: a bold name and a small tag that says what the boundary means (trusted / executed locally / modelled).
  * Edges: solid = call or control, dashed = read / data / uses, red dashed = agent-to-agent call, bold = crosses a boundary or is on the selected path.
  * `vertical=True` (phones) lays the diagram out top-to-bottom, collapses the 15-agent landscape to technology groups and stacks cluster members in one column."""
from html import escape
from content import PLATFORM_COLOR, LANES

OP_COLOR = {"ACTIVE": "#2e7d32", "DISABLED": "#b26a00", "REVOKED": "#b3261e", "ARCHIVED": "#6b7785", "RETAINED": "#1565c0", "DECOMMISSIONED": "#424242"}
STATE_COLOR = {"PRODUCTION": "#2e7d32", "PILOT": "#1565c0", "PROPOSED": "#6b7785", "IN_DEVELOPMENT": "#6b7785", "VALIDATING": "#6b7785", "DEPRECATED": "#b26a00",
               "RETIREMENT_IN_PROGRESS": "#b26a00", "RETIRED": "#424242"}
H = 'fontname="Helvetica"'

BOUNDARY = {
    "control": dict(color="#1f4e79", fill="#eef4fb", style="rounded,filled", pen=2, tag="TRUSTED · authority lives here"),
    "presentation": dict(color="#5b6b7b", fill="#f6f8fb", style="rounded,filled", pen=1.5, tag="NO AUTHORITY · displays and asks"),
    "runtime": dict(color="#2e7d32", fill="#eef7ee", style="rounded,filled", pen=2, tag="EXECUTED LOCALLY · sandbox"),
    "modelled": dict(color="#b26a00", fill="#fff9ec", style="rounded,dashed,filled", pen=2, tag="MODELLED · NOT LIVE · live interfaces reached: 0"),
    "shared": dict(color="#1565c0", fill="#eaf2fb", style="rounded,filled", pen=2, tag="detached, never deleted · used by other agents"),
    "dedicated": dict(color="#2e7d32", fill="#edf7ee", style="rounded,filled", pen=2, tag="retired together with the agent"),
    "actors": dict(color="#6b7785", fill="#f6f7f9", style="rounded,dashed,filled", pen=1.5, tag="OUTSIDE THE SYSTEM"),
    "logical": dict(color="#8a99a8", fill="#fafbfc", style="rounded,filled", pen=1.5, tag="LOGICAL GROUPING"),
}
LEGEND = {
    "boundaries": [("#1f4e79", "solid", "Control plane (trusted)"), ("#2e7d32", "solid", "Runtime sandbox (executed locally)"), ("#b26a00", "dashed", "Modelled platform (not live)"),
                   ("#1565c0", "solid", "Shared (stays)"), ("#6b7785", "dashed", "Outside the system")],
    "edges": [("solid arrow", "call / control"), ("dashed arrow", "read / data / uses"), ("red dashed", "agent-to-agent call"), ("bold", "crosses a boundary / selected path")],
}


def _q(s): return str(s).replace('"', "'")
def _h(s): return escape(str(s), quote=True)


def _dir(vertical): return "TB" if vertical else "LR"


def _head(vertical, extra="", nodesep=0.18, ranksep=0.7, fs=10):
    return (f'digraph G {{ rankdir={_dir(vertical)}; nodesep={nodesep}; ranksep={ranksep}; newrank=true; compound=true; pad=0.15; splines=true; '
            f'graph[{H},fontsize=11]; node[shape=box,style="rounded,filled",fillcolor="#ffffff",color="#8a99a8",{H},fontsize={fs},margin="0.12,0.06"]; edge[fontsize=8,{H},color="#7b8b9b",arrowsize=0.7]; {extra}')


def cluster(name, title, kind, body, sub=None):
    """A boundary: bold name + a small tag explaining the boundary kind; same look in every diagram."""
    b = BOUNDARY[kind]
    tag = _h(sub or b["tag"])
    return (f'subgraph "cluster_{name}" {{ label=<<b>{_h(title)}</b><br align="left"/><font point-size="8" color="{b["color"]}">{tag}</font><br align="left"/>>; labeljust=l; labelloc=t; '
            f'style="{b["style"]}"; color="{b["color"]}"; fillcolor="{b["fill"]}"; penwidth={b["pen"]}; margin=16; {body} }}')


def _stack(ids):
    """Invisible edges so that a cluster's members form one column (used on phones)."""
    return " ".join(f'"{a}" -> "{b}" [style=invis];' for a, b in zip(ids, ids[1:]))


# ============================================================================================ landscape
def landscape(estate, selected=None, fp=None, vertical=False):
    """Capability view: Agents (by technology) -> Platforms (modelled) -> Shared credentials/hosts. Selected agent path highlighted.
    On phones the 15 agents collapse to one node per technology (the selected agent is kept as its own node)."""
    plats = {p["id"]: p for p in estate["platforms"]}
    ag = estate["agents"]
    sel = next((a for a in ag if a["id"] == selected), None)
    sel_plats = set(sel["platforms"]) if sel else set()
    out = [_head(vertical, ranksep=0.9 if not vertical else 0.55, nodesep=0.12 if not vertical else 0.2)]
    techs = {}
    for a in ag: techs.setdefault(a["technology"], []).append(a)
    body = []
    if not vertical:
        for t, ags in techs.items():
            inner = []
            for a in ags:
                hl = a["id"] == selected
                col = STATE_COLOR.get(a["state"], "#6b7785")
                inner.append(f'"{a["id"]}" [label="{a["id"]} {_q(a["name"][:24])}",fillcolor="{col if hl else "#ffffff"}",fontcolor="{"white" if hl else "#1b2733"}",color="{col}",penwidth={3 if hl else 1}];')
            body.append(cluster(f"t_{t}", t.replace("_", " ").title(), "logical", " ".join(inner), sub=f"{len(ags)} agents"))
    else:
        for t, ags in techs.items():
            on = sel and sel["technology"] == t
            body.append(f'"T_{t}" [label="{_q(t.replace("_", " ").title())}\\n{len(ags)} agents",fillcolor="{"#dbe9f7" if on else "#ffffff"}",penwidth={3 if on else 1}];')
        if sel:
            body.append(f'"{sel["id"]}" [label="{sel["id"]} {_q(sel["name"][:22])}\\n(selected)",fillcolor="{STATE_COLOR.get(sel["state"], "#6b7785")}",fontcolor="white",penwidth=3];')
    out.append(cluster("agents", "AGENTS", "control", " ".join(body), sub="logical agents · governed by the control plane"))
    pb = []
    for pid, p in plats.items():
        c = PLATFORM_COLOR[pid]; on = pid in sel_plats
        pb.append(f'"{pid}" [label="{_q(p["name"])}\\n{len(p["agents"])} agents",fillcolor="{c}",fontcolor="white",penwidth={3 if on else 1},color="{"#000000" if on else c}"];')
    out.append(cluster("plat", "AGENT PLATFORMS", "modelled", " ".join(pb)))
    sb = []
    for pid, p in plats.items():
        sb.append(f'"{p["cred"]}" [label="credential\\n{p["cred"].replace("COMP-CRED-", "")}",fillcolor="{"#fff4d6" if pid in sel_plats else "#ffffff"}",color="{PLATFORM_COLOR[pid]}"];')
    sb.append('"COMP-MCP" [label="MCP gateway\\n(shared)"]; "COMP-MODELPROV" [label="model provider\\n(shared)"];')
    out.append(cluster("shared", "SHARED PLATFORM COMPONENTS", "shared", " ".join(sb)))
    if not vertical:
        for a in ag:
            hl = a["id"] == selected
            for pid in a["platforms"]:
                out.append(f'"{a["id"]}" -> "{pid}" [color="{PLATFORM_COLOR[pid] if hl else "#d5dde8"}",penwidth={2.5 if hl else 0.7}];')
            if hl:
                out.append(f'"{a["id"]}" -> "COMP-MCP" [color="#1565c0",penwidth=2,constraint=false]; "{a["id"]}" -> "COMP-MODELPROV" [color="#1565c0",penwidth=2,constraint=false];')
                if a.get("peer"): out.append(f'"{a["id"]}" -> "{a["peer"]}" [label="invokes",color="#c62828",penwidth=2,style=dashed,constraint=false];')
            elif a.get("peer"):
                out.append(f'"{a["id"]}" -> "{a["peer"]}" [color="#e6b8b8",style=dashed,constraint=false];')
    else:
        for t, ags in techs.items():
            for pid in sorted({x for a in ags for x in a["platforms"]}):
                out.append(f'"T_{t}" -> "{pid}" [color="#b8c2cc"];')
        if sel:
            for pid in sel["platforms"]:
                out.append(f'"{sel["id"]}" -> "{pid}" [color="{PLATFORM_COLOR[pid]}",penwidth=2.5];')
            out.append(f'"{sel["id"]}" -> "COMP-MCP" [color="#1565c0",penwidth=2,style=dashed,constraint=false];')
            if sel.get("peer"): out.append(f'"{sel["id"]}" -> "T_{next(a["technology"] for a in ag if a["id"] == sel["peer"])}" [label="invokes {sel["peer"]}",color="#c62828",style=dashed,constraint=false];')
    for pid, p in plats.items():
        out.append(f'"{pid}" -> "{p["cred"]}" [color="{PLATFORM_COLOR[pid]}",style=dashed{",penwidth=2.5" if pid in sel_plats else ""}];')
    first = next(iter(plats))
    out.append(f'"{first}" -> "COMP-MCP" [style=invis]; "{first}" -> "COMP-MODELPROV" [style=invis];')      # keep shared gateway/provider in the shared column
    out.append("}")
    return "\n".join(out)


# ============================================================================================ footprint
def footprint(fp, plan=None, vertical=False):
    """Consumers (outside) -> agent -> DEDICATED boundary (retired with the agent) and SHARED boundary (detached, never deleted)."""
    a = fp["agent"]
    disp = {d["component"]: d["disposition"] for d in (plan or {}).get("dispositions", [])}
    out = [_head(vertical, ranksep=1.0 if not vertical else 0.55)]
    out.append(f'"{a}" [label="{a}\\n{_q(fp["name"][:26])}\\n{fp["technology_label"]}",fillcolor="{STATE_COLOR.get(fp["state"], "#6b7785")}",fontcolor="white",penwidth=2];')
    cons = fp["inbound_consumers"][:8]
    if cons:
        inn = " ".join(f'"in{i}" [label="{_q(c["source"])}\\n({c["relationship"]})",fillcolor="#fde7e7",color="#c62828"];' for i, c in enumerate(cons))
        out.append(cluster("cons", "DEPENDANTS", "actors", inn + (_stack([f"in{i}" for i in range(len(cons))]) if vertical else ""), sub="outside this agent · they depend on it"))
        for i in range(len(cons)):
            out.append(f'"in{i}" -> "{a}" [color="#c62828",label="depends on",penwidth=1.6];')
    dd = []
    for c in fp["dedicated"]:
        d = disp.get(c["id"])
        dd.append(f'"{c["id"]}" [label="{_q(c["name"][:30])}\\n{c["type"]}{chr(92) + "n-> " + d if d else ""}",fillcolor="{OP_COLOR.get(c["operational"], "#e8f5e9") if c["operational"] != "ACTIVE" else "#ffffff"}"{",fontcolor=white" if c["operational"] not in ("ACTIVE", None) else ""}];')
    out.append(cluster("ded", "DEDICATED COMPONENTS", "dedicated", " ".join(dd) + (_stack([c["id"] for c in fp["dedicated"]]) if vertical else "")))
    for c in fp["dedicated"]:
        out.append(f'"{a}" -> "{c["id"]}" [color="#2e7d32"];')
    sh = []
    for s in fp["shared"]:
        last = not s["other_consumers"]
        pc = PLATFORM_COLOR.get(s["platform"], "#1565c0")
        sh.append(f'"{s["id"]}" [label="{_q(s["name"][:32])}\\n{len(s["other_consumers"])} other consumer(s)",fillcolor="{"#fff4d6" if last else "#ffffff"}",color="{"#e08a00" if last else pc}",penwidth={2.5 if last else 1.2}];')
    out.append(cluster("sh", "SHARED COMPONENTS", "shared", " ".join(sh) + (_stack([s["id"] for s in fp["shared"]]) if vertical else "")))
    for s in fp["shared"]:
        out.append(f'"{a}" -> "{s["id"]}" [color="{PLATFORM_COLOR.get(s["platform"], "#1565c0")}",style=dashed,label="detach"];')
    if not vertical:                                           # wide clusters: second half of the members one column to the right, so the diagram is half as tall
        for ids in ([c["id"] for c in fp["dedicated"]], [s["id"] for s in fp["shared"]]):
            h = (len(ids) + 1) // 2
            if len(ids) > 5:
                out.extend(f'"{ids[i]}" -> "{ids[i + h]}" [style=invis];' for i in range(len(ids) - h))
    out.append("}")
    return "\n".join(out)


# ============================================================================================ lanes (layered architecture / live run)
LANE_BOUNDARY = [("ctl", "COCKPIT & CONTROL PLANE", "control", ["Experience", "Control plane", "Retirement engine", "Evidence"]),
                 ("run", "RUNTIME SANDBOX", "runtime", ["Gateway & admission", "Agent runtime", "MCP tool layer"]),
                 ("mod", "MODELLED PLATFORMS & DATA", "modelled", ["Platforms", "Credentials & data"])]


def lanes(active=None, platform_hint=None, vertical=False):
    """The layered architecture grouped into three boundaries; `active` lane highlighted (used by the live-run replay)."""
    out = [_head(True, nodesep=0.3, ranksep=0.4, fs=11)]
    idx = {l: i for i, l in enumerate(LANES)}
    for name, title, kind, members in LANE_BOUNDARY:
        body = []
        for l in members:
            on = l == active; i = idx[l]
            body.append(f'L{i} [label="{_h(l)}",fillcolor="{"#1f4e79" if on else "#ffffff"}",fontcolor="{"white" if on else "#1b2733"}",penwidth={3 if on else 1},color="{"#0b2a4a" if on else "#b8c2cc"}",width=1.6,height=0.7];')
        out.append(cluster(name, title, kind, " ".join(body)))
    for i in range(1, 8):
        cross = any(LANES[i - 1] in m and LANES[i] not in m for _n, _t, _k, m in LANE_BOUNDARY)
        lab = ',label="crosses a boundary"' if cross else ""
        out.append(f'L{i-1} -> L{i} [color="{"#b26a00" if cross else "#9aa7b4"}",penwidth={2.2 if cross else 1}{lab}];')
    out.append(f'L{idx["Evidence"]} [label="Evidence\\n(hash-chained)"]; L{idx["Retirement engine"]} -> L{idx["Evidence"]} [style=dashed,label="records",constraint=false];')
    out.append("}")
    return "\n".join(out)


# ============================================================================================ suite flow
def flow(states_by_lane=None, vertical=False):
    """Static request-flow diagram of the suite (Complete architecture page): actors -> presentation -> control plane -> runtime -> modelled platforms."""
    act = cluster("act", "PEOPLE (DEMO PERSONAS)", "actors", 'PER [label="Owner · reviewer · operator · validator\\nDEMO personas, role-checked server-side",shape=box];')
    pres = cluster("pres", "PRESENTATION", "presentation", 'UI [label="Cockpit UI\\nhome - journey - build - operate"]; ADV [label="Governance advisor\\ndeterministic, read-only"];')
    ctl = cluster("ctl", "CONTROL PLANE", "control",
                  'API [label="Control-plane API\\nroles, state machines"]; ENG [label="Retirement engine\\nD01-D18, persisted steps"]; TOOLS [label="Typed read tools\\nfootprint, impact, consumers"]; EV [label="Evidence store\\nhash-chained events",shape=cylinder];')
    run = cluster("run", "RUNTIME SANDBOX", "runtime", 'GW [label="Gateway\\nlifecycle admission"]; WK [label="Worker processes\\n1 per deployment"]; MCP [label="Shared MCP server\\ntool-level authorization"];')
    plat = cluster("plat", "AGENT PLATFORMS", "modelled", 'SAP [label="SAP BTP / Joule"]; SF [label="Salesforce"]; AIF [label="AI Foundation"]; AWS [label="AWS AgentCore"]; GCP [label="Google Vertex"];')
    edges = ('{rank=same; PER; UI; ADV} {rank=same; TOOLS; API; ENG; EV} {rank=same; GW; WK; MCP} {rank=same; SAP; SF; AIF; AWS; GCP} '
             'PER -> UI [label="use"]; UI -> ADV [label="ask"]; UI -> API [label="act",penwidth=2,color="#b26a00"]; ADV -> TOOLS [label="read"]; TOOLS -> API [style=dashed,label="read"]; '
             'API -> ENG; ENG -> EV; API -> EV [style=invis]; '
             'ENG -> GW [label="close admission",penwidth=2,color="#b26a00"]; GW -> WK; WK -> MCP; ENG -> WK [label="stop / verify",penwidth=2,color="#b26a00"]; '
             'MCP -> SAP [style=dashed]; MCP -> SF [style=dashed]; MCP -> AIF [style=dashed]; MCP -> AWS [style=dashed]; MCP -> GCP [style=dashed];')
    return _head(True, nodesep=0.3, ranksep=0.55, fs=12) + act + pres + ctl + run + plat + edges + "}"


# ============================================================================================ legend
def legend_html():
    b = "".join(f'<span style="display:inline-flex;align-items:center;margin:2px 10px 2px 0;font-size:.8rem;color:#33424f"><span style="display:inline-block;width:16px;height:10px;border:2px {st_} {c};'
                f'border-radius:3px;margin-right:5px;background:#fff"></span>{_h(t)}</span>' for c, st_, t in LEGEND["boundaries"])
    e = " · ".join(f"<b>{_h(a)}</b> {_h(t)}" for a, t in LEGEND["edges"])
    return f'<div class="legend">{b}<div style="font-size:.78rem;color:#5b6b7b;margin-top:2px">Edges: {e}</div></div>'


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


def describe(dot: str) -> str:
    """Plain-text alternative for a diagram: its boundaries (with meaning), its elements and the number of connections. Parsed from the DOT source."""
    import re as _re
    from html import unescape
    bounds = [(unescape(a), unescape(_re.sub(r"<[^>]+>", "", b))) for a, b in _re.findall(r'<b>(.*?)</b><br[^>]*/><font[^>]*>(.*?)</font>', dot)]
    nodes = []
    for m in _re.finditer(r'(?:"[^"]+"|\b[A-Za-z]\w*) \[label="([^"]+)"', dot):
        lab = m.group(1).replace("\\n", " · ")
        if lab not in nodes:
            nodes.append(lab)
    edges = len(_re.findall(r"->", dot))
    out = ["**Boundaries**"] + [f"- {a}: {b}" for a, b in bounds] if bounds else []
    out += ["", f"**Elements ({len(nodes)})**: " + "; ".join(nodes[:40]) + (" …" if len(nodes) > 40 else ""), "", f"**Connections**: {edges} (solid = call or control, dashed = read or data, red dashed = agent-to-agent call)."]
    return "\n".join(out)

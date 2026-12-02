"""Architecture: Live run (replay a request/retirement through the layers) and Complete architecture (landscape, suite, inventory, drill-down)."""
import time
import pandas as pd
import streamlit as st
import common as U
import diagrams as D
import view_ops as VO
from content import LANES, PLATFORM_COLOR, PRESETS


# ======================================================================= live run
def live_run():
    U.header("ARCHITECTURE / LIVE RUN", "Follow a retirement through the architecture")
    st.markdown("Every governed action passes the same layers. Replay a recorded run step by step: the highlighted layer is where that evidence event happened. "
                "Replays are built from real evidence events of a local run, not from a script.")
    U.badges("EXECUTED_LOCAL_SANDBOX", "SIMULATED")
    ss = st.session_state
    src = st.radio("Source", ["Live estate retirement", "Record a demo run (isolated sandbox)"], horizontal=True)
    timeline = None
    label = ""
    if src.startswith("Live"):
        rs = [r for r in (U.get("/retirements") or [])]
        if not rs:
            st.info("No retirement has been run on the live estate yet. Walk the journey, or record a demo run.")
        else:
            rid = st.selectbox("Retirement", [r["id"] for r in reversed(rs)], format_func=lambda i: f"{i} · {next(r['scope_type'] + ' ' + r['target'] + ' · ' + r['state'] for r in rs if r['id'] == i)}")
            ev = U.get(f"/events?limit=600&op={rid}") or []
            timeline = [{"action": e["action"], "resource": e["resource"], "result": e["result"], "actor": e["actor"], "class": e["classification"], "sim_time": e["sim_time"][:10]} for e in ev]
            label = rid
    else:
        cat = U.get("/scenarios") or {}
        name = st.selectbox("Scenario", list(cat), index=list(cat).index("hybrid_sap_aws_retirement") if "hybrid_sap_aws_retirement" in cat else 0, format_func=lambda k: f"{k.replace('_', ' ')} — {cat[k]}")
        if st.button("Record run"):
            r = U.api("POST", "/scenarios/run", {"name": name, "session": ss.sid})
            if r:
                ss.replay = r
        r = ss.get("replay")
        if r:
            timeline = r["timeline"]
            label = r["scenario"]
            st.caption(f"Recorded {r['scenario']}: {'PASSED' if r['passed'] else 'FAILED'} · {r['events']} events")
    if not timeline:
        U.footer()
        return
    n = len(timeline)
    c1, c2, c3, c4 = st.columns([1, 1, 1, 3])
    speed = c3.selectbox("Speed", ["0.25x", "1x", "4x"], index=1)
    i = ss.get("ri", 0)
    if c1.button("Restart"):
        i = ss.ri = 0
    play = c2.button("Play replay", type="primary")
    i = st.slider("Replay step", 0, n, min(i, n), key="ri_slider") if not play else i
    sp = {"0.25x": 0.8, "1x": 0.25, "4x": 0.04}[speed]
    left, right = st.columns([2, 3])
    ph_l, ph_r = left.empty(), right.empty()

    def show(k):
        k = max(0, min(k, n))
        cur = timeline[k - 1] if k else None
        lane = D.lane_for(cur["action"]) if cur else None
        U.diagram(D.lanes(lane, vertical=U.is_mobile()), container=ph_l)
        with ph_r.container():
            if cur:
                st.markdown(f"**Step {k} / {n}** · layer **{lane}** · `{cur['action']}` on `{cur['resource']}` → **{cur['result']}** · {cur['actor']} · {cur['sim_time']} " + U.badge(cur["class"]), unsafe_allow_html=True)
            else:
                st.markdown(f"**Step 0 / {n}** — press Play or move the slider.")
            lo = max(0, k - 14)
            U.df([{"#": j + 1, "layer": D.lane_for(t["action"]), "action": t["action"], "resource": t["resource"], "result": t["result"]} for j, t in enumerate(timeline[lo:k], start=lo)][::-1], height=420)
    if play:
        for k in range(i, n + 1):
            show(k)
            ss.ri = k
            time.sleep(sp)
    else:
        ss.ri = i
        show(i)
    st.markdown(D.legend_html(), unsafe_allow_html=True)
    st.caption(f"Replaying {label}. Layers: " + " → ".join(LANES))
    U.footer()


# ======================================================================= complete architecture
def complete():
    U.header("ARCHITECTURE / COMPLETE ARCHITECTURE", "Complete architecture")
    e = U.get("/estate")
    cn = U.get("/components") or []
    dp = U.get("/dependencies") or []
    if not e:
        return
    st.markdown('<div class="banner">Modelled landscape — platform names are generic and nothing is tenant-verified</div>', unsafe_allow_html=True)
    st.markdown("Every component and flow below is derived from the synthetic estate in the control plane. Not shown: networks, identity providers, real SAP/Salesforce/AWS/GCP tenants, "
                "and how each platform actually reaches the shared services — these are modelled, not verified.")
    U.kpis([("Platforms", len(e["platforms"])), ("Agents", len(e["agents"])), ("Components", len(cn)), ("Dependency edges", len([d for d in dp if d["lifecycle_state"] in ("ACTIVE", "SUSPENDED")])),
            ("Ended edges (history)", len([d for d in dp if d["lifecycle_state"] == "ENDED"])), ("Live interfaces reached", 0)])
    tabs = st.tabs(["Landscape diagram", "Agent suite architecture", "Data & credential flow", "Component inventory", "Platform drill-down", "Flows", "Deployment options"])
    with tabs[0]:
        ids = ["(none)"] + [a["id"] for a in e["agents"]]
        sel = st.selectbox("Highlight an agent's path", ids, index=ids.index(st.session_state.focus) if st.session_state.focus in ids else 0)
        U.diagram(D.landscape(e, None if sel == "(none)" else sel, vertical=U.is_mobile()), "Dashed red = agent-to-agent calls (often across platforms). Bold edges = the selected agent's platform and shared-component path." + (" Phone view: agents are grouped by technology; select an agent to see its own path." if U.is_mobile() else ""))
    with tabs[1]:
        U.diagram(D.flow(vertical=U.is_mobile()), "Boundaries: people and the cockpit have no authority; the control plane enforces roles and state machines; the runtime is a local sandbox; the platforms are modelled, never contacted.")
        st.markdown("**Separation of duties:** the advisor only reads; the control plane enforces roles and state machines; the retirement engine executes only approved plans; the validator is independent of the executor.")
    with tabs[2]:
        rows = []
        for p in e["platforms"]:
            rows.append({"platform": p["name"], "agents": len(p["agents"]), "shared credential (agents authenticate to the platform with it)": p["cred"], "shared host": p["host"],
                         "shared data/service components": ", ".join(p["data"]), "dedicated principals per agent": "yes (e.g. SAP tech-user, AWS role, GCP SA)" if p["id"] in ("PLT-SAP", "PLT-AWS", "PLT-GCP") else "agent identity + topic/index"})
        U.df(rows)
        st.markdown("Credential layering: **platform credential (shared, retained)** ← **agent's dedicated platform principal (revoked with the agent)** ← **agent MCP identity & grant (revoked with the agent)**.")
    with tabs[3]:
        f1, f2 = st.columns(2)
        own = f1.multiselect("Ownership", ["SHARED", "DEDICATED", "EXTERNAL"], default=["SHARED", "EXTERNAL"])
        ty = f2.multiselect("Type", sorted({c["component_type"] for c in cn}))
        U.df([{"id": c["id"], "name": c.get("name", ""), "type": c["component_type"], "ownership (declared)": c["ownership_classification"], "owner": c["component_owner"], "lifecycle": c["lifecycle_state"], "operational": c.get("operational"),
               "platform": c.get("platform", ""), "owner agent": c.get("owner_agent") or ""} for c in cn if c["ownership_classification"] in own and (not ty or c["component_type"] in ty)], height=460)
    with tabs[4]:
        pid = st.selectbox("Platform", [p["id"] for p in e["platforms"]], format_func=lambda i: next(p["name"] for p in e["platforms"] if p["id"] == i))
        p = next(x for x in e["platforms"] if x["id"] == pid)
        st.markdown(f"**{p['name']}** — credential `{p['cred']}` ({p['credential_state']}), host `{p['host']}`")
        U.df([{"agent": a["id"], "name": a["name"], "state": a["state"], "role": "hosted here" if a["host_platform"] == pid else "uses its credential", "also on": ", ".join(x.replace("PLT-", "") for x in a["platforms"] if x != pid)}
              for a in e["agents"] if pid in a["platforms"]])
        hy = [a for a in e["agents"] if pid in a["platforms"] and len(a["platforms"]) > 1]
        if hy:
            st.info("Hybrid agents on this platform share credentials across platforms: " + ", ".join(f"{a['id']} ({'+'.join(x.replace('PLT-', '') for x in a['platforms'])})" for a in hy))
    with tabs[5]:
        cnt = {}
        for d in dp:
            if d["lifecycle_state"] in ("ACTIVE", "SUSPENDED"):
                cnt[d["relationship_type"]] = cnt.get(d["relationship_type"], 0) + 1
        st.bar_chart(pd.Series(cnt))
        st.markdown("**Agent-to-agent calls**")
        U.df([{"caller": d["source_resource_id"], "callee": d["target_resource_id"], "verification": d["verification_state"]} for d in dp if d["relationship_type"] == "INVOKES" and d["lifecycle_state"] != "ENDED"])
        if U.tech():
            U.df([d for d in dp][:300], ["id", "source_resource_id", "relationship_type", "target_resource_id", "verification_state", "lifecycle_state"], height=400)
    with tabs[6]:
        U.df([{"profile": "LOCAL_FULL", "runtime": "Real MCP server + one OS process per deployment + API + UI", "evidence": "EXECUTED_LOCAL_SANDBOX", "status": "implemented, this cockpit"},
              {"profile": "IN-PROCESS", "runtime": "Simulated workers, direct tool calls (not MCP protocol)", "evidence": "EXECUTED_LOCAL_SANDBOX (runtime=INPROC)", "status": "simulations & tests"},
              {"profile": "REPLAY_ONLY", "runtime": "Static recorded runs, no controls", "evidence": "recorded", "status": "prepared, NOT published"},
              {"profile": "HOSTED MULTI-USER", "runtime": "PostgreSQL, real IdP, durable queue, hardened sandboxes", "evidence": "-", "status": "not built"},
              {"profile": "PLATFORM ADAPTERS", "runtime": "SAP BTP, Salesforce, AWS, GCP, CMDB", "evidence": "-", "status": "DISABLED - documentation only"}])
    U.footer()


# ======================================================================= reference
def reference():
    U.header("REFERENCE / RESEARCH & STANDARDS", "Research & standards")
    st.warning("ALDW is a PROJECT reference model, not an industry-certified standard. No ISO compliance is claimed. Some sources could not be read; they are marked ACCESS_LIMITED.")
    def csv(n):
        p = U.DOCS / "research" / n
        return pd.read_csv(p) if p.exists() else None
    t1, t2, t3, t4 = st.tabs(["Source register", "Claim traceability", "LinkedIn coverage", "Industry practices & sources"])
    with t1:
        d = csv("SOURCE_REGISTER.csv")
        if d is not None:
            f = st.multiselect("Evidence status", sorted(d["evidence_status"].unique()), default=sorted(d["evidence_status"].unique()))
            st.dataframe(d[d["evidence_status"].isin(f)], use_container_width=True, hide_index=True)
    with t2:
        d = csv("CLAIM_TRACEABILITY.csv")
        if d is not None:
            st.dataframe(d, use_container_width=True, hide_index=True)
    with t3:
        d = csv("LINKEDIN_COVERAGE_MATRIX.csv")
        if d is not None:
            st.dataframe(d, use_container_width=True, hide_index=True)
    with t4:
        VO.practices_tab()
    U.footer()

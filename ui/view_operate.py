"""Operate: run agents/workers, hands-on simulations (isolated sandboxes), dependencies & platforms, evidence & assurance."""
import json
import pandas as pd
import streamlit as st
import common as U
import diagrams as D
import view_identity as VI
import view_ops as VO
from content import PRESETS


def render():
    U.header("OPERATE", "Operate — run, simulate, observe, assure")
    t1, t2, t6, t5, t3, t4 = st.tabs(["Run agents & workers", "Hands-on simulations", "Portfolio economics", "Identity & permissions", "Dependencies & platforms", "Evidence & assurance"])
    with t1:
        runs()
    with t2:
        sims()
    with t3:
        deps()
    with t4:
        assurance()
    with t5:
        VI.render()
    with t6:
        VO.portfolio_tab()
    U.footer()


def runs():
    U.badges("EXECUTED_LOCAL_SANDBOX", "SYNTHETIC_FIXTURE")
    w = U.get("/workers")
    if not w:
        return
    rows = [{"deployment": x["deployment"], "agent": x["agent"], "desired": x["desired"], "observed": x["observed"], "pid": x["pid"], "port": x["port"], "runtime": x["runtime_mode"],
             "admission": x["admission"], "os alive": x["verify"]["pid_alive"], "port open": x["verify"]["port_open"], "heartbeat s": x["heartbeat_age_s"]} for x in w]
    U.df(rows, height=260)
    ids = sorted({x["agent"] for x in w})
    agent = st.selectbox("Agent to run", ids, index=ids.index(st.session_state.focus) if st.session_state.focus in ids else 0)
    c1, c2 = st.columns([2, 1])
    mode = c1.selectbox("Execution mode", ["DETERMINISTIC", "FIXTURE_MODEL (scripted, labelled)", "LIVE_MODEL (DEFERRED_NOT_AUTHORIZED)"])
    U.action_panel("EXEC_OPERATOR → gateway with the ops delegated identity.", "Agent admitting, not suspended, worker running.", "Real MCP protocol tool calls when the full stack runs; FIXTURE_MODEL is not live inference.")
    if c2.button("Execute through the gateway", type="primary"):
        r = U.api("POST", f"/execute/{agent}", {"agent_id": agent, "mode": mode.split(" ")[0]}, role="EXEC_OPERATOR")
        if r:
            U.badges(r["evidence_class"])
            st.markdown(f"Transport `{r['transport']}` · workload `{r['result'].get('workload')}`" + (f" · model `{r.get('model')}`" if r.get("model") else ""))
            st.markdown("**Tool activity**")
            U.df(r["tool_calls"])
            st.markdown("**Output**")
            st.json(r["result"])
    st.markdown("**Recent runtime decisions (allowed / denied by layer)**")
    o = U.get("/observations?limit=40") or []
    U.df(list(reversed(o)), ["at", "caller", "target", "tool", "outcome"], height=260)


def sims():
    st.markdown("Each run builds an **isolated sandbox** for your session; it cannot affect other sessions or the live estate. Runtime is in-process simulated workers; the business calendar is simulated.")
    cat = U.get("/scenarios")
    if not cat:
        return
    groups = {"Technology profiles": ["sap_agent_with_peer_consumer", "salesforce_agent_retirement", "custom_aif_agent_retirement", "hybrid_sap_aws_retirement", "hybrid_sap_gcp_retirement"],
              "Platform components": ["last_consumer_platform_credential", "shared_platform_credential_blocked", "impact_preview_hybrid", "shared_component_protection"],
              "Governance controls": ["successful_retirement", "stale_approval", "unknown_dependency", "brownout_unexpected_consumer", "in_flight_transaction", "legal_hold", "partial_failure",
                                      "emergency_suspension", "version_only_retirement", "external_consumer_preservation", "restoration"],
              "Identity & access": ["cross_platform_identity_lifecycle"],
              "Full lifecycle": ["full_lifecycle_new_agent"]}
    g = st.radio("Group", list(groups), horizontal=True)
    name = st.selectbox("Simulation", groups[g], format_func=lambda k: f"{k.replace('_', ' ')} — {cat[k]}")
    if st.button("Run simulation", type="primary"):
        with st.spinner("Running the simulation in an isolated sandbox…"):
            r = U.api("POST", "/scenarios/run", {"name": name, "session": st.session_state.sid})
        if r:
            st.session_state.sim = r
    r = st.session_state.get("sim")
    if r:
        (st.success if r["passed"] else st.error)(f"{r['scenario']}: {'PASSED' if r['passed'] else 'FAILED'} — {len(r['steps'])} checks, {r['events']} evidence events")
        U.badges(r["evidence_class"], "SIMULATED")
        U.df([{"check": s["what"], "expected": s["expected"][:60], "observed": s["observed"][:60], "": "✅" if s["pass"] else "❌"} for s in r["steps"]])
        if r.get("views"):
            st.markdown("**Before / after permission views** (synthetic SAP + Microsoft Entra ledger — simulated revocation)")
            VI.before_after(r["views"])
        st.caption("Replay this run step by step on the Architecture → Live run page.")
        if st.button("Open this run in Live run →"):
            st.session_state.replay = r
            st.switch_page("spaces/live_run.py")


def deps():
    e = U.get("/estate")
    if not e:
        return
    st.markdown("**Platform → shared components → agents**")
    rows = []
    for p in e["platforms"]:
        rows.append({"platform": p["name"], "vendor": p["vendor"], "agents using it": ", ".join(p["agents"]), "# agents": len(p["agents"]), "shared credential": p["cred"],
                     "credential state": p["credential_state"], "shared host": p["host"]})
    U.df(rows)
    st.caption("A shared platform credential can only be retired by its own component retirement, after every consumer is gone. Retiring an agent only detaches it.")
    comp = st.selectbox("Who consumes…", [c["id"] for c in (U.get("/components") or []) if c["ownership_classification"] in ("SHARED", "EXTERNAL")], index=0)
    r = U.get(f"/graph/impact/{comp}")
    if r:
        agents = [c for c in r["direct_consumers"]]
        st.markdown(f"`{comp}` has **{len(agents)}** direct consumers: {', '.join(agents)}")
        st.markdown(f"Transitive reverse impact: **{len(r['reverse'])}** resources")
    ana = U.get("/graph/analysis") or {}
    c1, c2, c3 = st.columns(3)
    c1.markdown("**Cycles**"); c1.write(ana.get("cycles") or "none")
    c2.markdown("**Orphans**"); c2.write(ana.get("orphans") or "none")
    c3.markdown("**Environment violations**"); c3.write(ana.get("env_violations") or "none")
    st.markdown("**Shared-asset analysis** (declared ownership vs observed consumers)")
    U.df([s for s in ana.get("shared", []) if s["declared"] in ("SHARED", "EXTERNAL")], ["component", "declared", "consumers", "flag"])


def assurance():
    v = U.get("/evidence/verify")
    if v:
        (st.success if v["ok"] else st.error)(f"Hash chain {'intact' if v['ok'] else 'BROKEN'} · head `{v['head'][:16]}…` — tamper-evidence only, not non-repudiation.")
    t1, t2, t3 = st.tabs(["Event log", "Acceptance criteria", "Findings & limits"])
    with t1:
        ev = U.get("/events?limit=300") or []
        cls = st.multiselect("Evidence class", sorted({e["classification"] for e in ev}), default=sorted({e["classification"] for e in ev}))
        U.df(list(reversed([{"seq": e["seq"], "date": e["sim_time"][:10], "op": e["operation_id"], "actor": e["actor"], "resource": e["resource"], "action": e["action"], "result": e["result"], "class": e["classification"]}
                            for e in ev if e["classification"] in cls])), height=360)
    with t2:
        p = U.DOCS / "governance" / "ac_results.json"
        if p.exists():
            r = json.loads(p.read_text())
            st.caption(f"Generated {r['generated']} from an executed pytest run: {r['summary']}")
            U.df(r["rows"], ["id", "requirement", "actual_result", "limitations"], height=420)
        else:
            st.warning("Run scripts/build_matrix.py to generate the matrix.")
    with t3:
        VO.findings_panel()

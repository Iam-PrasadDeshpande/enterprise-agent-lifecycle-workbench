"""Build: the agent development lifecycle - portfolio, onboarding, gates, transitions, deployment, suspension."""
import pandas as pd
import streamlit as st
import common as U
import view_ops as VO
from content import STATES, ROLE_PERSONA

GATES = [("validation_passed", "INDEPENDENT_VALIDATOR", "Validation / evaluation passed"), ("security_review", "SECURITY_REVIEWER", "Security review"),
         ("architecture_review", "ARCH_REVIEWER", "Architecture review"), ("business_approval", "BUSINESS_OWNER", "Business approval")]
NEXT = {"PROPOSED": ["IN_DEVELOPMENT"], "IN_DEVELOPMENT": ["VALIDATING"], "VALIDATING": ["PILOT", "IN_DEVELOPMENT"], "PILOT": ["PRODUCTION", "DEPRECATED"], "PRODUCTION": ["DEPRECATED"], "DEPRECATED": ["PRODUCTION"]}
TRANS_ROLE = {("PROPOSED", "IN_DEVELOPMENT"): "AGENT_OWNER", ("IN_DEVELOPMENT", "VALIDATING"): "AGENT_OWNER", ("VALIDATING", "IN_DEVELOPMENT"): "AGENT_OWNER",
              ("VALIDATING", "PILOT"): "CHANGE_APPROVER", ("PILOT", "PRODUCTION"): "CHANGE_APPROVER", ("PILOT", "DEPRECATED"): "BUSINESS_OWNER",
              ("PRODUCTION", "DEPRECATED"): "BUSINESS_OWNER", ("DEPRECATED", "PRODUCTION"): "BUSINESS_OWNER"}


def lifecycle_bar(state):
    h = ""
    for s in STATES:
        cls = "on" if s == state else ("done" if STATES.index(s) < STATES.index(state) else "")
        h += f'<span class="step {cls}">{s.replace("_", " ").title()}</span>'
    st.markdown(h, unsafe_allow_html=True)


def render():
    U.header("BUILD / AGENT LIFECYCLE", "Agent lifecycle — from proposal to production")
    st.markdown("This is the **development cycle** that precedes retirement. Every transition is checked server-side: role, validation gates, defined path. "
                "Agents are governed objects with an owner, a technology profile, platform footprint and (from day one) a retirement policy.")
    e = U.get("/estate")
    if not e:
        return
    ags = e["agents"]
    f1, f2, f3 = st.columns(3)
    tech = f1.multiselect("Technology", list(e["technologies"]), format_func=lambda t: e["technologies"][t])
    plat = f2.multiselect("Platform", [p["id"] for p in e["platforms"]], format_func=lambda i: next(p["name"] for p in e["platforms"] if p["id"] == i))
    stt = f3.multiselect("State", sorted({a["state"] for a in ags}))
    rows = [a for a in ags if (not tech or a["technology"] in tech) and (not plat or set(plat) & set(a["platforms"])) and (not stt or a["state"] in stt)]
    st.dataframe(pd.DataFrame([{"id": a["id"], "name": a["name"], "technology": a["technology_label"], "platforms": ", ".join(p.replace("PLT-", "") for p in a["platforms"]), "state": a["state"],
                                "risk": a["risk"], "dedicated": a["dedicated"], "shared": a["shared"], "peer": a["peer"] or ""} for a in rows]), use_container_width=True, hide_index=True)
    ids = [a["id"] for a in ags]
    cur = st.session_state.focus if st.session_state.focus in ids else ids[0]
    aid = st.selectbox("Open agent (drill-down)", ids, index=ids.index(cur), format_func=lambda i: f"{i} · {next(a['name'] for a in ags if a['id'] == i)}")
    st.session_state.focus = aid
    agent = next(a for a in (U.get("/agents") or []) if a["id"] == aid)
    st.markdown(f"## {aid} · {agent['agent_name']}")
    lifecycle_bar(agent["lifecycle_state"])
    t1, t2, t3, t4, t5 = st.tabs(["Overview", "Gates & transitions", "Deployments & operations", "Onboard a new agent", "Operations & economics"])
    with t1:
        fp = U.get(f"/agents/{aid}/footprint")
        U.kpis([("Technology", fp["technology_label"]), ("Host platform", fp["host_platform"].replace("PLT-", "")), ("Dedicated", len(fp["dedicated"])), ("Shared", len(fp["shared"])), ("Dependants", len(fp["inbound_consumers"]))])
        st.markdown(f"**Purpose:** {agent['purpose']}  \n**Business owner:** {agent['business_owner']} · **Technical owner:** {agent['technical_owner']} · **Risk:** {agent['risk_classification']} · **Workload:** `{agent['workload']}`")
        if st.button("Analyse retirement impact for this agent →"):
            st.switch_page("spaces/journey_1.py")
        if U.tech():
            st.markdown("**History**")
            U.df(agent.get("history", []))
    with t2:
        gates = agent.get("gates", {})
        st.markdown("**Validation gates** (all four are required for PRODUCTION; validation + security for PILOT)")
        cols = st.columns(4)
        for col, (g, role, label) in zip(cols, GATES):
            ok = gates.get(g)
            col.markdown(f'<div class="card {"active" if ok else ""}"><div class="lead">{role}</div><b>{label}</b><p>{"✅ passed" if ok else "⏳ pending"}</p></div>', unsafe_allow_html=True)
            if not ok and agent["lifecycle_state"] not in ("RETIRED", "RETIREMENT_IN_PROGRESS") and col.button(f"Record as {role.split('_')[0].title()}", key="g" + g):
                if U.api("POST", f"/agents/{aid}/gate", {"gate": g}, role=role) is not None:
                    U.refresh(); st.rerun()
        U.action_panel("Each gate needs its own role; transitions need the role shown per edge.", "Defined transition; PRODUCTION needs all four gates.", "lifecycle_state changes and an evidence event is written.")
        VO.promotion_box(aid, agent["lifecycle_state"])
        st.markdown("**Advance the lifecycle**")
        opts = NEXT.get(agent["lifecycle_state"], [])
        if not opts:
            st.caption("No user-driven transitions from this state (retirement is governed by the journey).")
        for to in opts:
            role = TRANS_ROLE.get((agent["lifecycle_state"], to), "BUSINESS_OWNER")
            if st.button(f"→ {to.replace('_', ' ').title()}  (as {role.replace('_', ' ').title()})", key="t" + to):
                if U.api("POST", f"/agents/{aid}/transition", {"to": to, "reason": "cockpit"}, role=role) is not None:
                    U.refresh(); st.rerun()
        U.last_action_note()
    with t3:
        deps = [d for d in (U.get("/deployments") or []) if d["agent_id"] == aid]
        U.df(deps, ["id", "version_id", "state", "desired_state", "observed_state", "admission", "runtime_mode", "host_platform"])
        c1, c2, c3 = st.columns(3)
        if c1.button("Deploy a version (operator)", disabled=agent["lifecycle_state"] not in ("PILOT", "PRODUCTION") or bool(deps), help="Needs a PILOT or PRODUCTION agent that is not deployed yet."):
            r = U.api("POST", f"/agents/{aid}/deploy", role="EXEC_OPERATOR")
            if r:
                st.success(f"Deployment {r['deployment']} started."); U.refresh()
        if agent["suspended"]:
            if c2.button("Resume from suspension"):
                U.api("POST", f"/agents/{aid}/resume", role="BUSINESS_OWNER"); U.refresh(); st.rerun()
        elif c2.button("Emergency suspend (reversible)", disabled=agent["lifecycle_state"] not in ("PILOT", "PRODUCTION", "DEPRECATED"), help="Available while the agent is PILOT, PRODUCTION or DEPRECATED."):
            U.api("POST", f"/agents/{aid}/suspend", {"reason": "cockpit incident drill"}, role="SECURITY_REVIEWER"); U.refresh(); st.rerun()
        if c3.button("Run this agent once →"):
            st.switch_page("spaces/operate.py")
        st.caption("Suspension is a separate, reversible control: the lifecycle state does not change and the dependency analysis still counts a suspended consumer.")
    with t4:
        if st.session_state.get("reg_note"):
            st.success(st.session_state.pop("reg_note"))
        st.markdown("Register a new agent: it starts **PROPOSED**, with dedicated components, an identity and a least-privilege grant provisioned from its technology profile. "
                    "Dependencies are DECLARED_ONLY until runtime observation verifies them.")
        c1, c2 = st.columns(2)
        name = c1.text_input("Name", "Expense Policy Assistant")
        technology = c1.selectbox("Technology profile", list(e["technologies"]), format_func=lambda t: e["technologies"][t])
        purpose = c2.text_area("Purpose", "Answers expense policy questions")
        risk = c2.selectbox("Risk", ["LOW", "MEDIUM", "HIGH"], index=1)
        st.caption("Platforms and the starter workload are derived from the technology profile (e.g. Hybrid SAP + GCP → SAP and GCP credentials, demand-forecast workload).")
        if st.button("Register agent (as Agent owner)", type="primary"):
            r = U.api("POST", "/agents/register", {"name": name, "technology": technology, "purpose": purpose, "risk": risk}, role="AGENT_OWNER")
            if r:
                st.session_state.focus = r["id"]
                st.session_state.reg_note = f"Registered {r['id']} in state {r['state']}. It is now selected above: pass its gates, deploy and later retire it."
                U.refresh()
                st.rerun()                               # re-render so the new agent is in the lists immediately
    with t5:
        VO.agent_tab(aid)
    U.footer()

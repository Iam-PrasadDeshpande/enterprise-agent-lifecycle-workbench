"""My Home: advisor prompt, how-it-works stage cards, estate at a glance, agent suite."""
import pandas as pd
import streamlit as st
import common as U
import diagrams as D
from content import JOURNEY, PRESETS, PROMPT_CHIPS, PLATFORM_COLOR


def render():
    U.header("AGENT LIFECYCLE COCKPIT", "Ask the lifecycle agents")
    c = st.columns(3)
    if c[0].button("Retire an agent → footprint & impact", use_container_width=True):
        st.switch_page("spaces/journey_1.py")
    if c[1].button("Build / onboard an agent → lifecycle", use_container_width=True):
        st.switch_page("spaces/build.py")
    if c[2].button("See platform dependencies → architecture", use_container_width=True):
        st.switch_page("spaces/architecture.py")
    st.markdown("How do we retire an enterprise agent without breaking the platforms and agents that share its components? "
                "The suite answers from synthetic evidence across **five technology profiles and 15 agents**: it reads the footprint, previews the impact, "
                "and lets you walk the governed retirement yourself. The advisor below is **deterministic and read-only** — it plans typed read calls and shows the trace; "
                "approvals and every change happen only in the journey, on the server. A live LLM planner can plug in behind the same tool contract once authorized.")
    ss = st.session_state
    pre = PRESETS[ss.preset]
    q = st.text_input("Ask", value=ss.get("ask_q", f"Retire {ss.focus} and show what shared components stay"), key="ask_box", label_visibility="collapsed")
    go = st.button("Run plan →", type="primary")
    st.markdown("<span class='small'>Try:</span>", unsafe_allow_html=True)
    cols = st.columns(2)
    for i, ch in enumerate(PROMPT_CHIPS):
        if cols[i % 2].button(ch, key=f"chip{i}", use_container_width=True):
            ss.ask_q = ch
            st.session_state.run_chip = ch
            st.rerun()
    if ss.get("run_chip"):
        q, go = ss.pop("run_chip"), True
    st.caption(f"Effective scenario: **{ss.preset} · {pre[0]}** (focus agent {ss.focus}). Change it in the sidebar.")
    if go and q:
        r = U.api("POST", "/advisor/ask", {"question": q}, quiet=True)
        if r:
            ss.advice = r
    r = ss.get("advice")
    if r:
        st.markdown(U.pill("Routed: " + r["intent"].replace("_", " ").title()) + U.badge("EXECUTED_LOCAL_SANDBOX") + f"<span class='small'> {r['planner']}</span>", unsafe_allow_html=True)
        a, b = st.columns([3, 2])
        with a:
            st.markdown(r["answer"])
            if r["refused_writes"]:
                st.warning(r["refused_writes"])
            nx = r["next"]
            if nx.get("agent"):
                if st.button(f"Open {nx['agent']} in the retirement journey →"):
                    ss.focus = nx["agent"]
                    st.switch_page("spaces/journey_1.py")
        with b:
            st.markdown("**Plan and trace (all READ)**")
            U.df([{"step": p["step"], "tool": p["tool"], "args": str(p["args"])} for p in r["plan"]])
            U.df([{"tool": t["tool"], "effect": t["effect"], "result": t["summary"]} for t in r["trace"]])
    t1, t2, t3 = st.tabs(["How it works", "Estate at a glance", "Agents & architecture"])
    with t1:
        cols = st.columns(len(JOURNEY))
        for col, s in zip(cols, JOURNEY):
            with col:
                st.markdown(f'<div class="card"><div class="lead">Lead: {s["lead"]}</div><h4>{s["n"]} {s["title"]}</h4><p>{s["question"]}</p></div>', unsafe_allow_html=True)
                if st.button(f"Open stage {s['n']}", key=f"open{s['n']}"):
                    st.switch_page(f"spaces/journey_{s['n']}.py")
        st.caption("Reversible controls come first (stages 2-3a), irreversible ones last (grant revocation, runtime removal). Closure is by an independent validator, on evidence.")
    with t2:
        glance()
    with t3:
        suite()
    U.footer()


def glance():
    e = U.get("/estate")
    s = U.get("/summary")
    if not e or not s:
        return
    cn = U.get("/components") or []
    U.kpis([("Agents", len(e["agents"])), ("Technology profiles", len(e["technologies"])), ("Platforms", len(e["platforms"])),
            ("Components", len(cn)), ("Shared / external", s["shared"]), ("Live interfaces reached", 0)])
    cols = st.columns(len(e["technologies"]))
    for col, (t, lab) in zip(cols, e["technologies"].items()):
        ags = [a for a in e["agents"] if a["technology"] == t]
        col.markdown(f'<div class="card"><div class="lead">{lab}</div><h4>{len(ags)} agents</h4><p>{", ".join(a["id"] for a in ags)}</p></div>', unsafe_allow_html=True)
    st.markdown("**Agents × platforms** — one row per agent; ● = uses the platform's shared credential, ◆ = hosted there")
    rows = []
    for a in e["agents"]:
        r = {"agent": f"{a['id']} {a['name']}", "technology": a["technology_label"], "state": a["state"] + (" (suspended)" if a["suspended"] else "")}
        for p in e["platforms"]:
            r[p["name"].split(" ")[0]] = ("●" if p["id"] in a["platforms"] else "") + ("◆" if a["host_platform"] == p["id"] else "")
        r["shared"] = a["shared"]
        r["dedicated"] = a["dedicated"]
        r["last consumer of"] = ", ".join(a["last_consumer_of"])
        rows.append(r)
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    left, right = st.columns(2)
    with left:
        st.markdown("**Needs attention**")
        att = []
        att += [f"Retirement {r} is BLOCKED" for r in s["blocked_retirements"]]
        att += [f"Retirement {r} awaiting approval" for r in s["awaiting_approval"]]
        att += [f"Pending finance obligation {o}" for o in s["pending_obligations"]]
        drift = U.get("/consistency", quiet=True) or []
        att += [f"Drift: {d['kind']} ({d['resource']})" for d in drift]
        for a in att or ["Nothing needs attention."]:
            st.markdown(f"- {a}")
    with right:
        st.markdown("**Lifecycle distribution**")
        st.bar_chart(pd.Series(s["lifecycle_distribution"]))
    st.markdown("**Landscape** (select an agent in the sidebar scenario to highlight its path)")
    U.diagram(D.landscape(e, st.session_state.focus, vertical=U.is_mobile()))


def suite():
    st.markdown("The suite is an orchestrator-and-tools design: **UI → advisor/orchestrator → typed tool layer → deterministic domain engines → evidence**, with governance separate from execution.")
    rows = [("Governance advisor", "Home", "Plans read-only calls from a question; refuses writes", "deterministic"),
            ("Footprint & impact engine", "Stage 1", "Dedicated vs shared components, dependants, what-if plan", "deterministic"),
            ("Planner & approvals", "Stage 2", "Versioned plan, blockers, dry run, bound approvals", "deterministic + human approval"),
            ("Retirement executor", "Stage 3", "D01-D14 persisted steps, brownout, revocation, removal", "deterministic, EXEC_OPERATOR"),
            ("Verifier", "Stage 4", "Probes every path; regression of survivors; drift", "deterministic, independent"),
            ("Closure validator", "Stage 5", "C1-C9 criteria with evidence; independent of executor", "human/validator")]
    U.df([{"component": a, "where": b, "does": c, "nature": d} for a, b, c, d in rows])
    tools = U.get("/advisor/tools", quiet=True)
    st.markdown("**Typed tool layer used by the advisor (all `effect = READ`)**")
    U.df(tools or [])

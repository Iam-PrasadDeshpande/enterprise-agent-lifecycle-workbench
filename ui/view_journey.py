"""Retirement journey: five stages on one template (Understand -> Plan -> Execute -> Verify -> Close)."""
import json
import pandas as pd
import streamlit as st
import common as U
import view_ops as VO
import diagrams as D
from content import JOURNEY, PRESETS, STATES

OPEN = ("REQUESTED", "ASSESSING", "BLOCKED", "PLAN_READY", "AWAITING_APPROVAL", "APPROVED", "EXECUTING", "VERIFYING", "RECOVERY_REQUIRED")


def agents_label():
    e = U.get("/estate", fresh=True) or {"agents": []}
    return {a["id"]: f"{a['id']} · {a['name']} · {a['technology_label']} · {a['state']}" for a in e["agents"]}


def _remember(key):
    """on_change: the user's own choice is stored under a plain key (widget keys are garbage-collected when a page does not render them)."""
    st.session_state[key + "_choice"] = st.session_state[key]


def _synced_select(label, key, options, current, **kw):
    """Selectbox that follows `current` when it was changed ELSEWHERE (scenario, other page, advisor) but keeps the user's own choice otherwise."""
    ss = st.session_state
    if ss.get(key + "_seen") != current or ss.get(key + "_choice") not in options:
        ss[key + "_choice"] = current                  # external change (or first visit): follow it
    ss[key] = ss[key + "_choice"]
    val = st.selectbox(label, options, key=key, on_change=_remember, args=(key,), **kw)
    ss[key + "_choice"] = ss[key + "_seen"] = val
    return val


def pick_agent(key):
    lab = agents_label()
    ids = list(lab)
    if not ids:
        return None
    cur = st.session_state.focus if st.session_state.focus in ids else ids[0]
    aid = _synced_select("Agent in focus", key, ids, cur, format_func=lambda i: lab[i])
    st.session_state.focus = aid
    return aid


def my_retirements(aid, scope=None):
    rs = U.get("/retirements", fresh=True) or []
    return [r for r in reversed(rs) if r["target"] == aid and (scope is None or r["scope_type"] == scope)]


def select_ret(aid, key):
    rs = my_retirements(aid)
    if not rs:
        st.info("No retirement exists for this agent yet. Start one in stage 1.")
        return None
    ids = [r["id"] for r in rs]
    cur = st.session_state.rid if st.session_state.rid in ids else ids[0]
    rid = _synced_select("Retirement", key, ids, cur, format_func=lambda i: f"{i} · {next(r['state'] for r in rs if r['id'] == i)}")
    st.session_state.rid = rid
    return rid


def ret_detail(rid):
    U.refresh()
    return U.get(f"/retirements/{rid}")


def state_pill(s):
    cls = {"COMPLETED": "rev", "APPROVED": "rev", "BLOCKED": "irr", "RECOVERY_REQUIRED": "irr"}.get(s, "")
    return U.pill(s, cls)


# ======================================================================= stage 1
def stage1():
    U.stage_header(1)
    aid = pick_agent("s1_agent")
    if not aid:
        return
    fp = U.get(f"/agents/{aid}/footprint")
    imp = U.get(f"/impact/AGENT/{aid}")
    if not fp or not imp:
        return
    U.badges("EXECUTED_LOCAL_SANDBOX", "MODELLED")
    shared_keep = [s for s in fp["shared"] if s["other_consumers"]]
    last = [s for s in fp["shared"] if not s["other_consumers"]]
    st.markdown(f"**{fp['technology_label']}** · platforms {', '.join(fp['platforms'])} · hosted on {fp['host_platform']}")
    U.kpis([("Host platform", fp["host_platform"].replace("PLT-", "")), ("Platforms", len(fp["platforms"])), ("Dedicated components", len(fp["dedicated"])), ("Shared components", len(fp["shared"])),
            ("Inbound dependants", len({c["source"] for c in fp["inbound_consumers"]})), ("Blockers today", len(imp["blockers"]))])
    U.diagram(D.footprint(fp, imp, vertical=U.is_mobile()))
    st.caption("Green = dedicated (goes with the agent) · blue = shared (stays) · amber border = last known consumer (candidate for a separate component retirement) · red = dependants.")
    t1, t2, t3, t4 = st.tabs(["Dedicated — retired with the agent", "Shared — detached, never deleted", "Dependants", "Impact preview"])
    disp = {d["component"]: d for d in imp["dispositions"]}
    with t1:
        U.df([{"component": c["id"], "what": c["name"], "type": c["type"], "planned disposition": disp.get(c["id"], {}).get("disposition", "-"), "why": disp.get(c["id"], {}).get("rationale", "")} for c in fp["dedicated"]])
    with t2:
        U.df([{"component": s["id"], "what": s["name"], "platform": s["platform"], "other consumers": ", ".join(s["other_consumers"]) or "— none —", "effect": s["effect"]} for s in fp["shared"]])
        if shared_keep:
            st.success(f"{len(shared_keep)} shared components keep serving other consumers. Platform credentials are never revoked by an agent retirement.")
        if last:
            st.warning(f"{len(last)} shared component(s) would lose their last known consumer: {', '.join(s['id'] for s in last)}. They are flagged for separate review, not deleted.")
    with t3:
        U.df([{"dependant": c["source"], "relationship": c["relationship"], "on": c["target"]} for c in fp["inbound_consumers"]])
        if fp["peers_out"]:
            st.markdown(f"This agent also **invokes** {', '.join(fp['peers_out'])} (peer call across platforms).")
        st.caption("Dependants must acknowledge a migration arrangement in stage 2 before the plan can proceed.")
    with t4:
        st.markdown(f"Completeness: **{imp['completeness']}** · approvals needed: **{', '.join(imp['required_roles'])}**")
        U.df(imp["blockers"]) if imp["blockers"] else st.success("No blockers at this moment.")
        st.caption("This preview is read-only: it builds the plan in memory and changes nothing.")
    if U.tech():
        with st.expander("Technical details: dependency edges touching this agent"):
            deps = [d for d in (U.get("/dependencies") or []) if d["source_resource_id"] == aid or d["target_resource_id"] == aid]
            U.df(deps, ["id", "source_resource_id", "relationship_type", "target_resource_id", "verification_state", "lifecycle_state"])
    st.divider()
    if fp["state"] == "RETIRED":
        st.info("This agent is already RETIRED.")
    else:
        open_ = [r for r in my_retirements(aid, "AGENT") if r["state"] in OPEN]
        if open_:
            st.session_state.rid = open_[0]["id"]
            st.success(f"Retirement {open_[0]['id']} is already open ({open_[0]['state']}).")
        reason = st.text_input("Reason for retirement", "Replaced by manual SOP / platform consolidation")
        if not open_ and st.button(f"Start retirement of {aid} →", type="primary"):
            r = U.api("POST", "/retirements", {"scope_type": "AGENT", "target": aid, "reason": reason}, role="BUSINESS_OWNER")
            if r:
                st.session_state.rid = r["id"]
                U.refresh()
                st.switch_page("spaces/journey_2.py")
        if open_:
            U.next_button(1)
    U.last_action_note()
    U.footer()


# ======================================================================= stage 2
def stage2():
    U.stage_header(2)
    aid = pick_agent("s2_agent")
    rid = select_ret(aid, "s2_ret") if aid else None
    if not rid:
        U.footer()
        return
    d = ret_detail(rid)
    ret, plan = d["retirement"], d["retirement"].get("plan")
    st.markdown(f"**{rid}** {state_pill(ret['state'])} plan v{ret['plan_version']} " + (f"· plan hash `{ret['plan_hash'][:12]}…`" if ret.get("plan_hash") else ""), unsafe_allow_html=True)
    s_ = ret["state"]
    need = [r_ for r_ in (plan or {}).get("required_roles", []) if r_ not in {a["role"] for a in d["approvals"] if a["status"] == "ACTIVE"}]
    U.callout({"REQUESTED": "**Next:** generate the plan (Execution operator).", "ASSESSING": "**Next:** generate the plan (Execution operator).",
               "BLOCKED": "**Next:** clear the blockers below (owners acknowledge dependants), then refresh the plan.",
               "AWAITING_APPROVAL": "**Next:** collect approvals from " + ", ".join(r_.replace("_", " ").title() for r_ in need) + ". Optionally dry-run first.",
               "APPROVED": "**Next:** continue to stage 3 and execute.", "EXECUTING": "Execution is under way — continue in stage 3.", "COMPLETED": "This retirement is complete — see stage 5.",
               "CANCELLED": "This retirement was cancelled."}.get(s_, f"State {s_}."))
    b = st.columns(4)
    U.action_panel("EXEC_OPERATOR requests assessment; plan generation is read-only.", "Retirement REQUESTED/BLOCKED.", "Versioned plan with blockers, dispositions and approval list.")
    if b[0].button("Generate / refresh plan"):
        if U.api("POST", f"/retirements/{rid}/assess", role="EXEC_OPERATOR") is not None:
            U.refresh(); st.rerun()
    if b[1].button("Dry run (0 mutations)", disabled=not plan, help="Generate the plan first."):
        r = U.api("POST", f"/retirements/{rid}/dry-run", role="EXEC_OPERATOR")
        if r:
            st.success(f"Dry run complete: {r['mutations']} mutations; stale={r['stale']}.")
    if b[2].button("Cancel retirement", disabled=ret["state"] in ("COMPLETED", "CANCELLED"), help="This retirement has already finished."):
        if U.api("POST", f"/retirements/{rid}/cancel", role="BUSINESS_OWNER") is not None:
            U.refresh(); st.rerun()
    if not plan:
        st.info("Generate the plan to continue.")
        U.footer()
        return
    st.markdown("## 1 · Blockers")
    if plan["blockers"]:
        for bl in plan["blockers"]:
            c1, c2 = st.columns([3, 2])
            c1.markdown(f"🔴 **{bl['code']}** — {bl.get('detail', '')}")
            if bl.get("consumer_key"):
                src, tgt = bl["detail"].split(" -> ")
                arr = c2.text_input("Migration arrangement", "Consumer migrated / manual procedure agreed", key="arr" + bl["consumer_key"])
                if c2.button(f"Acknowledge {src} → {tgt}", key="ack" + bl["consumer_key"]):
                    if U.api("POST", "/consumers/ack", {"source": src, "target": tgt, "arrangement": arr}, role="AGENT_OWNER") is not None:
                        st.info("Acknowledged. Refresh the plan to re-evaluate.")
            elif bl["code"].startswith("DEPENDENCY_COMPLETENESS") or bl["code"] == "UNKNOWN_DEPENDENCY":
                c2.caption("An owner must resolve the undeclared/unknown dependency, then refresh the plan.")
    else:
        st.success("No blocking conditions.")
    st.markdown("## 2 · What will happen to each component")
    rows = [{"component": x["component"], "type": x["type"], "ownership": x["ownership"], "disposition": x["disposition"], "why": x["rationale"]} for x in plan["dispositions"]]
    U.df(rows)
    with st.expander("Upstream consumers · in-flight work · obligations · residual risks"):
        st.write({"upstream_consumers": plan["upstream_consumers"], "in_flight_jobs": plan["in_flight"], "open_obligations": plan["open_obligations"], "cycles": plan["cycles"],
                  "legal_hold": plan["legal_hold_components"]})
        st.markdown("\n".join(f"- {r}" for r in plan["residual_risks"]))
    st.markdown("## 3 · Approvals bound to this plan")
    have = {a["role"]: a for a in d["approvals"] if a["status"] == "ACTIVE"}
    cols = st.columns(len(plan["required_roles"]) or 1)
    for col, role in zip(cols, plan["required_roles"]):
        with col:
            if role in have:
                col.markdown(f'<div class="card active"><div class="lead">{role}</div><b>Approved</b><p>by {have[role]["actor"]}<br>{have[role]["label"]}</p></div>', unsafe_allow_html=True)
            else:
                col.markdown(f'<div class="card"><div class="lead">{role}</div><b>Pending</b></div>', unsafe_allow_html=True)
                if col.button(f"Approve as {role.replace('_', ' ').title()}", key="ap" + role, disabled=ret["state"] != "AWAITING_APPROVAL", help="Approvals open once the plan is generated and awaiting approval."):
                    if U.api("POST", f"/retirements/{rid}/approve", role=role) is not None:
                        U.refresh(); st.rerun()
    st.caption("Approvals bind to the plan hash, scope and policy version, expire, and become stale if dependencies change. All approvals here are DEMO_APPROVAL.")
    if ret["scope_type"] == "AGENT":
        VO.notice_panel(rid, ret["target"], ret["state"])
    if ret["state"] == "APPROVED":
        st.success("Plan APPROVED.")
        U.next_button(2)
    U.last_action_note()
    U.footer()


# ======================================================================= stage 3
def run_once(rid):
    r = U.api("POST", f"/retirements/{rid}/run", {}, role="EXEC_OPERATOR")
    return r


def stage3():
    U.stage_header(3)
    aid = pick_agent("s3_agent")
    rid = select_ret(aid, "s3_ret") if aid else None
    if not rid:
        U.footer()
        return
    d = ret_detail(rid)
    ret = d["retirement"]
    s = U.get("/health") or {}
    st.markdown(f"**{rid}** {state_pill(ret['state'])} · simulated date **{str(s.get('sim_time', ''))[:10]}** " + U.badge("SIMULATED"), unsafe_allow_html=True)
    U.callout({"APPROVED": "**Next:** Run / resume (Execution operator) — or use Auto-play to walk through brownout and obligations in one click.",
               "EXECUTING": "**Next:** Run / resume. If it waits, advance the simulated clock or resolve the obligation shown below.", "RECOVERY_REQUIRED": "**Next:** fix the cause, then Run / resume (completed steps are persisted).",
               "VERIFYING": "**Next:** continue to stage 4 — verification already ran as part of execution.", "COMPLETED": "Retirement complete.",
               "BLOCKED": "Assessment was reopened — return to stage 2.", "AWAITING_APPROVAL": "Approvals are still missing — return to stage 2."}.get(ret["state"], f"State {ret['state']}."))
    c = st.columns(4)
    U.action_panel("EXEC_OPERATOR executes an approved plan only.", "APPROVED, fresh plan, outside the period-close window.", "Persisted steps; locks taken; admission closed; brownout waits on the simulated clock.")
    if c[0].button("Run / resume", type="primary", disabled=ret["state"] not in ("APPROVED", "EXECUTING", "RECOVERY_REQUIRED", "VERIFYING"), help="The plan must be APPROVED first (stage 2)."):
        r = run_once(rid)
        if r is not None:
            st.session_state.run_note = r
        U.refresh(); st.rerun()
    days = c[1].number_input("Advance days", 0.0, 30.0, float(4), key="adv")
    if c[2].button("Advance simulated clock"):
        if U.api("POST", "/clock/advance", {"days": days}, role="EXEC_OPERATOR") is not None:
            U.refresh(); st.rerun()
    if c[3].button("Auto-play to verification (demo)", disabled=ret["state"] not in ("APPROVED", "EXECUTING", "RECOVERY_REQUIRED"), help="The plan must be APPROVED first (stage 2)."):
        with st.spinner("Executing the retirement steps (admission closed, finance, access, runtime, artifacts, registry, verification)…"):
            log = []
            for _ in range(8):
                r = run_once(rid)
                if r is None:
                    break
                log.append(r)
                if r.get("waiting") == "BROWNOUT_IN_PROGRESS":
                    U.api("POST", "/clock/advance", {"days": 4}, role="EXEC_OPERATOR")
                elif r.get("waiting") == "OBLIGATIONS_OPEN":
                    for o in (U.get("/obligations") or []):
                        if o["status"] == "PENDING":
                            U.api("POST", f"/obligations/{o['id']}/resolve", {"resolution": "TRANSFERRED_TO_REPLACEMENT"}, role="BUSINESS_OWNER")
                elif r.get("state") == "VERIFYING":
                    break
        st.session_state.run_note = log[-1] if log else None
        U.refresh(); st.rerun()
    note = st.session_state.get("run_note")
    if note and note.get("waiting"):
        w = note["waiting"]
        if w == "BROWNOUT_IN_PROGRESS":
            st.info("**Brownout in progress.** New consumption is closed (reversible). Any unexpected caller reopens the assessment. Advance the simulated clock to continue.")
        elif w == "OBLIGATIONS_OPEN":
            st.warning("**Open finance obligations.** The business owner must resolve them before execution can continue.")
    for o in [o for o in (U.get("/obligations") or []) if o["status"] == "PENDING" and o["agent_id"] == ret["target"]]:
        st.warning(f"Pending obligation {o['id']} · {o['kind']} · amount {o['amount']} (synthetic)")
        if st.button(f"Resolve {o['id']} — transfer to replacement process", key=o["id"]):
            if U.api("POST", f"/obligations/{o['id']}/resolve", {"resolution": "TRANSFERRED_TO_REPLACEMENT"}, role="BUSINESS_OWNER") is not None:
                U.refresh(); st.rerun()
    if ret["state"] == "RECOVERY_REQUIRED":
        st.error("RECOVERY_REQUIRED — completed steps are persisted; irreversible steps are NOT claimed rolled back. Fix the cause, then Run / resume.")
    if ret["state"] == "BLOCKED":
        st.error("Assessment reopened (e.g. unexpected consumer during brownout). Admission was restored. Go back to stage 2 to reassess.")
    st.markdown("## Step log (intent vs observed)")
    have = {x["step"]: x for x in d["steps"]}
    plan = ret.get("plan") or {"steps": []}
    rows = []
    for sp in plan["steps"]:
        h = have.get(sp["step"], {})
        rev = sp["reversibility"]
        rows.append({"step": sp["step"], "name": sp["name"], "reversibility": ("🔒 " if "irrev" in rev else "↩ " if "revers" in rev else "") + rev, "status": h.get("status", "PENDING"),
                     "attempts": h.get("attempts"), "observed": json.dumps(h.get("result"))[: (600 if U.tech() else 110)] if h else ""})
    U.df(rows)
    if ret["state"] in ("VERIFYING", "COMPLETED"):
        st.success("Execution reached verification.")
        VO.cleanup_panel(aid)
        U.next_button(3)
    U.last_action_note()
    U.footer()


# ======================================================================= stage 4
def stage4():
    U.stage_header(4)
    aid = pick_agent("s4_agent")
    rid = select_ret(aid, "s4_ret") if aid else None
    if not rid:
        U.footer()
        return
    d = ret_detail(rid)
    ret = d["retirement"]
    if ret["state"] not in ("VERIFYING", "COMPLETED"):
        st.info(f"Verification runs at the end of execution (state now {ret['state']}). Finish stage 3 first.")
        U.footer()
        return
    ver, reg = ret.get("verification") or [], ret.get("regression") or {}
    U.kpis([("Paths probed", len(ver)), ("All denied as expected", "yes" if ver and all(v["pass"] for v in ver) else "NO"), ("Survivors compared", len(reg.get("compared", []))),
            ("Regressions", len(reg.get("diff", []))), ("Peer effects", len(reg.get("peer_effects", {})))])
    st.markdown("## Is the retired agent really unreachable? (every exposed path was attempted)")
    ent = [v for v in ver if v["path"].split(":")[0] in ("SAP", "ENTRA", "MCP", "OTHER")]
    if ent:
        pl = sorted({v["path"].split(":")[0] for v in ent})
        st.markdown(f"**Entitlement access attempts (simulated platforms):** {sum(1 for v in ent if v['pass'])} of {len(ent)} rejected across {', '.join(pl)}. "
                    "These are attempts against the synthetic SAP / Microsoft Entra / MCP ledger, not calls to a live platform.")
    U.df([{"path": v["path"], "expected": v["expected"], "observed": v["observed"], "result": "✅ pass" if v["pass"] else "❌ FAIL"} for v in ver])
    st.markdown("## Is everything else still working? (baseline vs after)")
    c1, c2 = st.columns(2)
    with c1:
        st.write(f"Compared {len(reg.get('compared', []))} surviving agents/consumers: " + ("all identical to baseline ✅" if not reg.get("diff") else f"DIFFERENT: {reg['diff']}"))
    with c2:
        pe = reg.get("peer_effects", {})
        if pe:
            st.warning("Peer effects (expected): " + "; ".join(f"{a}: {v['before']} → {v['after']}" for a, v in pe.items()))
        else:
            st.caption("No peer-call effects.")
    VO.cleanup_panel(aid)
    st.markdown("## Are the shared platform components still ACTIVE?")
    plan = ret["plan"]
    comps = {c["id"]: c for c in (U.get("/components") or [])}
    grants = {g["id"]: g for g in (U.get("/grants") or [])}
    rows = []
    for x in plan["dispositions"]:
        if x["ownership"] in ("SHARED", "SHARED/EXTERNAL", "EXTERNAL"):
            c = comps.get(x["component"], {})
            rows.append({"shared component": x["component"], "type": x["type"], "lifecycle": c.get("lifecycle_state"), "grant": grants.get(c.get("grant"), {}).get("status", "-"), "disposition": x["disposition"],
                         "other consumers left": len(x.get("remaining_consumers", []))})
    U.df(rows)
    st.markdown("## Drift between registry, desired and observed runtime state")
    drift = U.get("/consistency") or []
    st.success("No drift detected.") if not drift else U.df(drift)
    if U.tech():
        with st.expander("Technical details: raw verification and regression"):
            st.json({"verification": ver, "regression": reg})
    U.next_button(4)
    U.last_action_note()
    U.footer()


# ======================================================================= stage 5
CRIT = [("C1", "All execution steps D01–D16 done"), ("C2", "Every probed path denied the retired agent"), ("C3", "Survivors identical to baseline"), ("C4", "No unresolved finance obligations"),
        ("C5", "Agent's own grant revoked"), ("C6", "Archive digest recorded"), ("C7", "Completed accounting effects unchanged"), ("C8", "Shared components retained and ACTIVE"),
        ("C9", "Closed by an independent validator, not the executor"), ("C10", "No residual (orphaned) permission remains for the retired agent"),
        ("C11", "Shared identities still usable by surviving consumers"), ("C12", "Joint IT and business sign-off (when required)"),
        ("C13", "Every dedicated cleanup item (memory, S3, credentials, gateway, registries, Portkey, eval suite) terminal and verified"),
        ("C14", "No active agent-to-agent delegation chain through the retired agent remains"), ("C15", "No open incident against the retired agent")]


def stage5():
    U.stage_header(5)
    aid = pick_agent("s5_agent")
    rid = select_ret(aid, "s5_ret") if aid else None
    if not rid:
        U.footer()
        return
    d = ret_detail(rid)
    ret = d["retirement"]
    st.markdown(f"**{rid}** {state_pill(ret['state'])}", unsafe_allow_html=True)
    clo = next((c for c in (U.get("/closures", fresh=True) or []) if c["retirement"] == rid), None)
    if ret["state"] == "VERIFYING":
        U.callout("**Next:** closure by an Independent validator (must not be the executor).")
        st.markdown("## Closure criteria")
        U.df([{"criterion": f"{k} — {t}"} for k, t in CRIT])
        st.caption("The validator must differ from the executor; the control plane enforces this. Try closing as the wrong persona with guided mode off to see it rejected.")
        if st.button("Close retirement as independent validator", type="primary"):
            r = U.api("POST", f"/retirements/{rid}/close", role="INDEPENDENT_VALIDATOR")
            if r:
                U.refresh(); st.rerun()
    elif ret["state"] != "COMPLETED":
        st.info(f"State is {ret['state']}; reach VERIFYING first.")
    if clo or ret["state"] == "COMPLETED":
        clo = clo or next((c for c in (U.get("/closures") or []) if c["retirement"] == rid), None)
        if clo:
            (st.success if clo["accepted"] else st.error)(f"Closure {'ACCEPTED' if clo['accepted'] else 'REFUSED'} by {clo['validator']}")
            U.df([{"id": c["id"], "criterion": c["criterion"], "met": "✅" if c["met"] else "❌", "evidence": str(c["evidence"])[:90]} for c in clo["criteria"]])
            st.markdown("**Residual risks**")
            st.markdown("\n".join(f"- {r}" for r in clo["residual_risks"]))
        if ret["scope_type"] == "AGENT":
            VO.report_panel(rid)
            VO.incident_panel(ret["target"])
        st.markdown("## What changed")
        plan = ret["plan"]
        comps = {c["id"]: c for c in (U.get("/components") or [])}
        grants = {g["id"]: g for g in (U.get("/grants") or [])}
        rows = []
        for x in plan["dispositions"]:
            c = comps.get(x["component"], {})
            rows.append({"component": x["component"], "ownership": x["ownership"], "planned": x["disposition"], "now (operational)": c.get("operational"), "lifecycle": c.get("lifecycle_state"),
                         "grant status": grants.get(c.get("grant"), {}).get("status", "-")})
        U.df(rows)
        st.markdown("## Follow-ups")
        cands = [c for c in (U.get("/candidates") or []) if c["origin"] == rid]
        if cands:
            st.info("Separate component retirement candidates (independent owner, approvals and evidence required):")
            for cd in cands:
                c1, c2 = st.columns([3, 1])
                c1.markdown(f"**{cd['component']}** · {cd['disposition']} · {cd['status']}" + (f" — {cd.get('reason', '')}" if cd.get("reason") else ""))
                comp = comps.get(cd["component"], {})
                if cd["disposition"] == "REVIEW_FOR_RETIREMENT" and comp.get("lifecycle_state") == "ACTIVE" and c2.button("Open component retirement", key="cand" + cd["id"]):
                    r = U.api("POST", "/retirements", {"scope_type": "COMPONENT", "target": cd["component"], "reason": f"last known consumer retired ({rid})"}, role="COMPONENT_OWNER")
                    if r:
                        st.session_state.focus = cd["component"]
                        st.session_state.rid = r["id"]
                        st.success(f"Component retirement {r['id']} created. Continue in stage 2 (select it by target).")
        else:
            st.caption("No follow-up candidates.")
        if ret["scope_type"] == "AGENT" and ret["state"] == "COMPLETED":
            with st.expander("Restore this agent (verified artifacts + newly authorized credentials)"):
                st.markdown("Restoration verifies the archive digest and dependency compatibility, issues a **new** grant and deployment, and never reactivates the revoked grant.")
                if st.button("Restore agent (business owner + security reviewer, DEMO)"):
                    r = U.api("POST", "/restore", {"agent_id": ret["target"]}, role="BUSINESS_OWNER")
                    if r:
                        st.success(f"Restored: new grant {r['new_grant']}; old grant stays {r['old_grant_status']}.")
        c1, c2 = st.columns(2)
        if c1.button("Export tamper-evident evidence"):
            r = U.api("POST", "/evidence/export", role="AUDITOR")
            if r:
                st.success(f"{r['event_count']} events exported to `{r['dir']}`; chain head `{r['chain_head'][:16]}…`")
        v = U.get("/evidence/verify", quiet=True)
        if v:
            c2.markdown(f"Hash chain: **{'intact' if v['ok'] else 'BROKEN'}** · head `{v['head'][:14]}…`")
    U.last_action_note()
    U.footer()

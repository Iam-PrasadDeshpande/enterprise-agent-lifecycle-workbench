"""Operations & Economics UI: agent drill-down tab, promotion-signal box (Gates tab), portfolio economics (Operate) and the retirement cleanup panel.
All data is SYNTHETIC_FIXTURE served by the control-plane API; signals are recommendations only (no lifecycle state changes here)."""
import pandas as pd
import streamlit as st
import common as U

SEV = {"INFO": "🟢", "WARN": "🟠", "HIGH": "🔴"}
SIG_HELP = {"PROMOTION_READY": "eligible to request PILOT→PRODUCTION", "PROMOTION_BLOCKED": "do not promote yet", "DEPRECATION_CANDIDATE": "consider proposing PRODUCTION→DEPRECATED",
            "MODEL_EOL": "re-validate on a new model preset", "SDK_UPGRADE_REQUIRED": "SDK below the platform minimum", "BUDGET_ALERT": "spend near/over budget", "SAFETY_REVIEW": "review guardrail / policy-deny pattern"}


def _df(rec):
    d = pd.DataFrame(rec)
    d["date"] = pd.to_datetime(d["date"])
    return d.set_index("date")


def promotion_box(aid, state):
    v = U.get(f"/ops/agent/{aid}", fresh=True)
    if not v:
        return
    p = v["assessment"]["promotion"]
    st.markdown("**Signal gate (PROMOTION_READY / PROMOTION_BLOCKED)** — *in addition to the four human gates; the PILOT→PRODUCTION transition is refused while blocked*")
    if p["ready"]:
        st.success(f"PROMOTION_READY — every promotion criterion is met (synthetic telemetry as of {v['assessment']['as_of']}).")
    else:
        st.error("PROMOTION_BLOCKED — " + "; ".join(p["blocked_by"]))
    U.df([{"criterion": c["criterion"], "observed": str(c["observed"]), "required": str(c["required"]), "": "✅" if c["passed"] else "❌"} for c in p["criteria"]])
    if state != "PILOT":
        st.caption(f"This agent is {state}: the assessment is informational. The gate is enforced server-side on PILOT → PRODUCTION.")
    U.badges("SYNTHETIC_FIXTURE")


def agent_tab(aid):
    v = U.get(f"/ops/agent/{aid}", fresh=True)
    if not v or not v["telemetry"]:
        st.info("No operations telemetry for this agent yet. A newly registered agent has none until a pilot generates it, so PROMOTION_BLOCKED (no telemetry) applies.")
        return
    rec, ops = v["telemetry"], v["ops"]
    U.badges("SYNTHETIC_FIXTURE")
    st.caption(f"90 simulated days to {v['assessment']['as_of']} · environment {rec[-1]['environment']} · deterministic fixture, not measured. Sources modelled: " +
               " · ".join(f"{k}: {s}" for k, s in v["sources"].items() if k in ("usage", "tokens_cost", "slo", "quality")))
    d = _df(rec); w = d.tail(30); succ = w["successful_outcomes"].sum()
    U.kpis([("Invocations (30d)", f"{int(w['invocations'].sum()):,}"), ("Total cost (30d)", f"${w['total_cost_usd'].sum():,.0f}"),
            ("Cost / successful outcome", f"${w['total_cost_usd'].sum() / succ:.3f}" if succ else "-"), ("Eval score", f"{d['eval_score'].iloc[-1]:.3f}"),
            ("p95 latency", f"{int(w['p95_latency_ms'].mean())} ms"), ("Budget used", f"{v['assessment']['budget'].get('pct_of_budget', 0)}%")])
    st.markdown("#### Active signals (recommendations — never change state on their own)")
    if not v["signals"]:
        st.success("No active lifecycle signals under the current thresholds.")
    for x in v["signals"]:
        with st.expander(f"{SEV.get(x['severity'], '')} {x['type']} — {SIG_HELP.get(x['type'], '')}", expanded=True):
            st.markdown(f"**Recommendation:** {x['recommendation']}  \n" + "  \n".join(f"- {r}" for r in x["reasons"]))
            if U.tech():
                st.json(x["evidence"])
            st.caption(f"{x['evidence_class']} · config {x['config_version']} · state change: {x['state_change']}")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Usage trend** — invocations and active users")
        st.line_chart(d[["invocations", "active_users"]])
        st.markdown("**Tokens** — input / output / cached")
        st.area_chart(d[["input_tokens", "output_tokens", "cached_tokens"]])
        st.markdown(f"**Daily cost vs budget** — budget ${ops['monthly_budget_usd']:,}/month (≈ ${ops['monthly_budget_usd'] / 30:,.0f}/day)")
        cost = d[["total_cost_usd"]].rename(columns={"total_cost_usd": "daily total cost (USD)"})
        cost["daily budget share (USD)"] = ops["monthly_budget_usd"] / 30
        st.line_chart(cost)
        mo = d["total_cost_usd"].groupby(d.index.strftime("%Y-%m")).sum().to_frame("monthly cost (USD)")
        mo["budget (USD)"] = ops["monthly_budget_usd"]
        st.markdown("**Monthly cost vs budget** (the latest month is partial)")
        st.bar_chart(mo)
        st.markdown(f"**Cost per successful outcome** vs target ${ops['cost_per_outcome_target_usd']}")
        cp = d[["cost_per_successful_outcome"]].rename(columns={"cost_per_successful_outcome": "cost per successful outcome"})
        cp["target"] = ops["cost_per_outcome_target_usd"]
        st.line_chart(cp)
    with c2:
        st.markdown("**Eval score vs pass threshold**")
        ev = d[["eval_score", "pass_threshold"]]
        st.line_chart(ev)
        st.markdown("**p95 latency (ms)**")
        st.line_chart(d[["p95_latency_ms", "p50_latency_ms"]])
        st.markdown("**Error rate / tool failure rate**")
        st.line_chart(d[["error_rate", "tool_failure_rate"]])
        st.markdown("**Safety counters** — policy denies, guardrail hits, injection flags")
        st.bar_chart(d[["policy_denies", "guardrail_hits", "injection_flags"]].tail(30))
        st.markdown(f"**Business KPI vs target** — {rec[-1]['kpi_name']}")
        st.line_chart(d[["kpi_value", "kpi_target"]])
    st.markdown("#### Version lineage")
    U.df(ops["lineage"], ["version", "agent_version", "sdk_version", "model_preset", "prompt_version", "tool_schema_version"])
    cat = (v.get("catalogue") or {}).get(ops["model_preset"])
    if cat:
        st.caption(f"Model preset `{ops['model_preset']}` ({cat['provider']}) · provider end-of-life {cat['eol']} · SDK {ops['sdk_version']} (platform minimum {v['assessment']['sdk']['minimum']}) · "
                   f"monthly budget ${ops['monthly_budget_usd']:,} (alert at {ops['alert_threshold_pct']}%) · open security findings {ops['open_security_findings']}")
    with st.expander("Thresholds in force (single config; defaults shown; recorded in evidence)"):
        U.df([{"threshold": k, "value": val} for k, val in v["thresholds"].items()])
        st.caption(f"Config version {v['config_version']}. " + (f"Designed demo behaviour of this agent: {ops['designed_behaviour']}" if ops.get("designed_behaviour") else ""))
    incident_panel(aid)
    if st.button("Re-evaluate signals and record evidence", key=f"reeval_{aid}"):
        if U.api("POST", "/ops/evaluate", {}, role="AUDITOR") is not None:
            U.refresh(); st.rerun()


def portfolio_tab():
    p = U.get("/ops/portfolio", fresh=True)
    if not p:
        return
    U.badges("SYNTHETIC_FIXTURE")
    st.markdown("**Portfolio economics** — usage, cost, quality and lifecycle signals for every agent. Synthetic, deterministic fixtures (90 simulated days to "
                f"{p['as_of']}); **no live Portkey / Amplitude / AWS / Datadog / Confident AI connection.** Signals are recommendations; a human still decides through the gates.")
    t = p["totals"]
    U.kpis([("Agents with telemetry", t["agents"]), ("Invocations (30d)", f"{t['invocations_30d']:,}"), ("Total cost (30d)", f"${t['total_cost_30d']:,.0f}"),
            ("Cost / invocation", f"${t['cost_per_invocation_30d']}"), ("Agents with signals", t["agents_with_signals"])])
    f1, f2, f3 = st.columns(3)
    rows = [r for r in p["rows"] if r["telemetry"]]
    tech = f1.multiselect("Technology", sorted({r["technology"] for r in rows}), key="pe_tech")
    plat = f2.multiselect("Platform", sorted({x for r in rows for x in r["platforms"]}), key="pe_plat")
    stt = f3.multiselect("State", sorted({r["state"] for r in rows}), key="pe_state")
    sel = [r for r in rows if (not tech or r["technology"] in tech) and (not plat or set(plat) & set(r["platforms"])) and (not stt or r["state"] in stt)]
    st.dataframe(pd.DataFrame([{"id": r["id"], "name": r["name"], "state": r["state"], "technology": r["technology"], "platforms": ", ".join(x.replace("PLT-", "") for x in r["platforms"]),
                                "invocations 30d": r["invocations_30d"], "total cost 30d ($)": r["total_cost_30d"], "cost / outcome ($)": r["cost_per_outcome_30d"],
                                "eval score": r["eval_score"], "threshold": r["pass_threshold"], "budget used %": r["budget_pct"], "signals": ", ".join(r["signals"]) or "—"} for r in sel]),
                 use_container_width=True, hide_index=True)
    st.caption("Click a column header to sort. Cost per outcome = total cost ÷ successful outcomes over the last 30 simulated days.")
    st.markdown("#### Chargeback by business owner (last 30 simulated days)")
    cb = pd.DataFrame(p["chargeback"])
    if not cb.empty:
        st.dataframe(cb.assign(agents=cb["agents"].map(", ".join))[["owner", "agents", "cost_30d", "share_pct", "invocations_30d"]].rename(columns={"cost_30d": "cost 30d ($)", "share_pct": "share %"}),
                     use_container_width=True, hide_index=True)
        st.bar_chart(cb.set_index("owner")[["cost_30d"]])
    st.markdown("#### Active lifecycle signals")
    U.df([{"agent": x["agent"], "signal": x["type"], "severity": x["severity"], "recommendation": x["recommendation"], "why": "; ".join(x["reasons"])} for x in p["signals"]])
    c = U.get("/ops/config")
    with st.expander("Thresholds, defaults and model catalogue (synthetic) — one config, recorded in evidence"):
        if c:
            U.df([{"threshold": k, "value": c["thresholds"][k], "default": c["defaults"][k], "meaning": c["descriptions"][k]} for k in c["thresholds"]])
            U.df([{"preset": k, "provider": m["provider"], "end of life": m["eol"], "runs on": m["component"]} for k, m in c["catalogue"].items()])
            st.caption(f"Config version {c['version']}. Changing a threshold requires CHANGE_APPROVER and writes a SYNTHETIC_FIXTURE evidence event.")
            k1, k2, k3 = st.columns(3)
            key = k1.selectbox("Threshold", list(c["thresholds"]), key="pe_thr_key")
            val = k2.number_input("New value", value=float(c["thresholds"][key]), key="pe_thr_val")
            if k3.button("Apply threshold change (as Change approver)"):
                if U.api("POST", "/ops/config", {"key": key, "value": val}, role="CHANGE_APPROVER") is not None:
                    U.refresh(); st.rerun()
    if st.button("Re-evaluate signals and record evidence", key="pe_reeval"):
        if U.api("POST", "/ops/evaluate", {}, role="AUDITOR") is not None:
            U.refresh(); st.rerun()


def cleanup_panel(aid):
    c = U.get(f"/cleanup/{aid}", fresh=True)
    if not c:
        return
    st.markdown("#### Dedicated-component cleanup (explicit, verified, evidenced)")
    U.badges("SIMULATED")
    U.df([{"item": r["item"], "scope": r["scope"], "step": r["step"], "state": r["state"], "verified": "✅" if r["verified"] and r["state"] != "ACTIVE" else "—",
           "effect at retirement": r.get("effect", "")} for r in c["preview"]])
    st.caption(f"Execution label `{c['execution']}` — {c['note']}. Shared items are detached, never deleted (existing last-consumer logic).")


def findings_panel():
    """Findings & limits: established findings as a table; findings whose source document is absent as an explicit, styled SOURCE MISSING state (text is never invented)."""
    from html import escape
    from aldw import findings as F
    p = U.DOCS / "governance" / "FINDINGS_REGISTER.csv"
    if not p.exists():
        st.warning("Run scripts/build_research_docs.py to generate the findings register.")
        return
    rows = F.load(p)
    have = [r for r in rows if r["state"] == "ESTABLISHED"]
    miss = [r for r in rows if r["state"] == "SOURCE_MISSING"]
    probs = F.problems(rows)
    if probs:
        st.error("Findings register defect: " + "; ".join(probs[:5]))
    st.markdown(f"**{len(have)} findings with text** · **{len(miss)} findings whose source document is not in the repository** (rendered below as SOURCE MISSING; their text is not reconstructed).")
    st.dataframe(pd.DataFrame([{"id": r["finding_id"], "title": r["title"], "origin": r["origin"], "resolution / decision": r["resolution / design decision"],
                                "evidence": r["implementation or test evidence"], "status": r["status"]} for r in have]), use_container_width=True, hide_index=True)
    if miss:
        st.markdown("#### Source missing")
        by = {}
        for r in miss:
            by.setdefault(r["expected_source_path"], []).append(r["finding_id"])
        for path, ids in by.items():
            st.markdown(f'<div style="border:1px solid #b26a00;border-left:6px solid #b26a00;background:#fff7e6;color:#4a3000;padding:10px 14px;border-radius:6px;margin:6px 0">'
                        f'<b>SOURCE_MISSING</b> · {len(ids)} findings ({escape(', '.join(ids))}) · expected source: <code>{escape(path)}</code><br>'
                        f'<span style="font-size:0.85em">The document is not present in the repository, so the finding text cannot be shown. Nothing is invented; these rows stay OPEN until the source is supplied.</span></div>',
                        unsafe_allow_html=True)
        st.markdown("".join(f'<span style="display:inline-block;margin:2px;padding:2px 8px;border-radius:10px;background:#fff7e6;border:1px solid #b26a00;color:#4a3000;font-size:0.8em">{escape(r["finding_id"])} · SOURCE MISSING</span>' for r in miss),
                    unsafe_allow_html=True)


# ====================================================================== retirement practices (notice, chains, incidents, report) and sources
def notice_panel(rid, aid, state):
    st.markdown("#### Consumer notice, usage and delegation chains (industry practice: announce before retiring)")
    use = U.get(f"/notice/{aid}/usage", fresh=True)
    nt = U.get(f"/retirements/{rid}/notice", fresh=True)
    if use:
        u30 = use["usage_30d"] or {}
        U.kpis([("Known consumers", len(use["consumers"])), ("Invocations (30d, synthetic)", f"{u30.get('invocations', 0):,}"), ("Peak active users", u30.get("active_users", 0))])
        U.df([{"consumer": c["consumer"], "kind": c["kind"], "relationship": c["relationship"], "verification": c["verification"]} for c in use["consumers"]])
    ch = U.get(f"/chains/{aid}", fresh=True)
    if ch:
        rows = [{"direction": "calls this agent", "agent": x["agent"], "depth": x["depth"], "path": " -> ".join(x["path"])} for x in ch["upstream_callers"]] + \
               [{"direction": "called by this agent", "agent": x["agent"], "depth": x["depth"], "path": " -> ".join(x["path"])} for x in ch["downstream_callees"]]
        st.markdown("**Delegation chains** (agent-to-agent)")
        U.df(rows)
        if ch["inherited_reach"]:
            st.warning("Permission reach inherited through this agent: " + "; ".join(f"{x['caller']} can reach {', '.join(x['inherited_tools'])}" for x in ch["inherited_reach"][:3]))
        if ch["unmonitored_chains"]:
            st.caption(f"{len(ch['unmonitored_chains'])} chain(s) are deeper than one hop; they come from the declared dependency graph, not runtime observation.")
    if nt:
        st.info(f"Notice issued {nt['issued_at'][:10]} for {nt['days']} days; earliest execution {nt['earliest_execution'][:10]}"
                + (f" - WAIVED by {nt['waived']['by']}: {nt['waived']['reason']}" if nt["waived"] else (" - period elapsed" if nt["elapsed"] else " - execution is blocked until then")))
        if not nt["waived"] and not nt["elapsed"]:
            reason = st.text_input("Waiver reason (security reviewer)", key=f"wv_{rid}")
            if st.button("Waive notice period", key=f"wvb_{rid}"):
                if U.api("POST", f"/retirements/{rid}/notice/waive", {"reason": reason}, role="SECURITY_REVIEWER") is not None:
                    U.refresh(); st.rerun()
    elif state in ("REQUESTED", "ASSESSING", "BLOCKED", "PLAN_READY", "AWAITING_APPROVAL", "APPROVED"):
        d = st.number_input("Notice days", 1, 90, 14, key=f"nd_{rid}")
        if st.button("Issue consumer notice (as Business owner)", key=f"ni_{rid}"):
            if U.api("POST", f"/retirements/{rid}/notice", {"days": int(d)}, role="BUSINESS_OWNER") is not None:
                U.refresh(); st.rerun()
        st.caption("Optional per retirement. Once issued, execution waits for the simulated notice period (advance the simulated clock) unless waived.")


def incident_panel(aid):
    st.markdown("#### Incidents (response and post-incident review)")
    incs = [i for i in (U.get("/incidents", fresh=True) or []) if i.get("agent") == aid or i.get("resource") == aid]
    U.df([{"id": i["id"], "source": i["source"], "severity": i["severity"], "state": i["state"], "blocks closure": "yes" if i["blocks_closure"] else "no", "title": i["title"]} for i in incs])
    c1, c2 = st.columns(2)
    title = c1.text_input("New incident title", key=f"it_{aid}")
    if c1.button("Open incident (as Security reviewer)", key=f"io_{aid}"):
        if U.api("POST", "/incidents", {"agent": aid, "title": title, "severity": "MEDIUM"}, role="SECURITY_REVIEWER") is not None:
            U.refresh(); st.rerun()
    if c1.button("Open from active SAFETY_REVIEW signal", key=f"is_{aid}"):
        if U.api("POST", "/incidents", {"agent": aid, "from_signal": True}, role="SECURITY_REVIEWER") is not None:
            U.refresh(); st.rerun()
    openi = [i for i in incs if i["state"] == "OPEN"]
    if openi:
        pick = c2.selectbox("Resolve", [i["id"] for i in openi], key=f"ir_{aid}")
        rev = c2.text_input("Post-incident review note", key=f"irn_{aid}")
        if c2.button("Resolve with review (as Security reviewer)", key=f"irb_{aid}"):
            if U.api("POST", f"/incidents/{pick}/resolve", {"review": rev}, role="SECURITY_REVIEWER") is not None:
                U.refresh(); st.rerun()


def report_panel(rid):
    r = U.get(f"/retirements/{rid}/report", fresh=True)
    if not r:
        return
    st.markdown("#### Retirement report and knowledge handover")
    st.caption("Generated at closure from the retirement record, closure evidence and synthetic telemetry; preserved with the evidence chain.")
    U.kpis([("Successor", r["successor"] or "-"), ("Consumers notified", "yes" if r["consumers"]["notified"] else "no"), ("Tools revoked", len(r["manifest"]["tools_revoked"])), ("Criteria met", len(r["closure"]["criteria_met"]))])
    st.markdown(f"**Why:** {r['reason']} · **Accountable owner:** {r['accountable_owner']} · **Validator:** {r['validator']}")
    oc = r["operating_context"]
    st.markdown(f"**Operating context (synthetic, 30d):** {oc['invocations_30d']:,} invocations · ${oc['total_cost_30d_usd']:,} · last eval {oc['last_eval_score']:.3f} · signals at retirement: {', '.join(oc['lifecycle_signals_at_retirement']) or 'none'}")
    st.markdown("**Removed:** " + "; ".join(f"{k}: {', '.join(v)}" for k, v in r["removed"]["cleanup_items"].items()))
    with st.expander("Machine-readable successor / deprecation manifest"):
        st.json(r["manifest"])
    for ls in r["lessons"]:
        st.markdown(f"- *{ls['by']}*: {ls['text']}")
    t = st.text_input("Add a lesson learned", key=f"ls_{rid}")
    if st.button("Add lesson (as Business owner)", key=f"lsb_{rid}"):
        if U.api("POST", f"/retirements/{rid}/report/lesson", {"text": t}, role="BUSINESS_OWNER") is not None:
            U.refresh(); st.rerun()


def practices_tab():
    import practices as P
    st.markdown("**Industry and research practices on agent retirement, and how ALDW aligns.** The summary describes the core lifecycle; the table lists each source with what it says, what ALDW does about it, and the caveat.")
    st.warning(P.HONESTY)
    st.markdown("#### Core lifecycle (industry terms to ALDW)")
    st.dataframe(pd.DataFrame(P.LIFECYCLE, columns=["stage", "industry term", "ALDW state / mechanism", "controls and gates", "evidence"]), use_container_width=True, hide_index=True)
    st.markdown("#### Sources")
    stat = sorted({p[6] for p in P.PRACTICES})
    f = st.multiselect("ALDW status", stat, default=stat, key="pr_status")
    rows = [p for p in P.PRACTICES if p[6] in f]
    st.dataframe(pd.DataFrame([{"id": p[0], "source": p[1], "publisher": p[2], "type": p[3], "ALDW status": p[6], "ALDW mechanism": p[7], "evidence": "SEARCH_EXCERPT_ONLY"} for p in rows]),
                 use_container_width=True, hide_index=True)
    for p in rows:
        with st.expander(f"{p[0]} · {p[2]} - {p[1]}"):
            st.markdown(f"**What it says (retirement):** {p[5]}  \n**ALDW:** {p[6]} - {p[7]}  \n**Caveat:** {p[8]}  \n[{p[4]}]({p[4]})")
    st.markdown("#### Not built (roadmap, not claimed)")
    st.dataframe(pd.DataFrame(P.ROADMAP, columns=["item", "why not built"]), use_container_width=True, hide_index=True)

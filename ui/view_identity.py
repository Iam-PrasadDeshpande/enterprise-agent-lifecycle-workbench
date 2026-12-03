"""Operate -> Identity & permissions: owner leaver/mover recertification, before/after permission views, residual-access scan,
joint IT-business sign-off. Synthetic SAP + Microsoft Entra ledger; every revocation is SIMULATED (no live platform call)."""
import streamlit as st
import common as U

STATUS_ICON = {"ACTIVE": "🟢 ACTIVE", "REVOKED": "🔴 REVOKED", "DETACHED": "⚪ DETACHED (shared, kept for others)"}


def perm_table(rows, key="view"):
    U.df([{"platform": r["platform"], "type": r["type"], "principal": r["principal"], "scope": r["scope"],
           "state": STATUS_ICON.get(r["status"], r["status"]), "shared with": ", ".join(r.get("shared_with") or []) or "—",
           "declared": "yes" if r.get("declared", True) else "NO (found by scan)", "flag": r.get("flag") or ""} for r in rows])
    n = lambda s_: sum(1 for r in rows if r["status"] == s_)
    st.caption(f"Entitlements: {n('ACTIVE')} ACTIVE · {n('REVOKED')} REVOKED · {n('DETACHED')} DETACHED · {sum(1 for r in rows if not r.get('declared', True))} undeclared")


def before_after(views):
    """Render the recorded stage views of the identity scenario side by side."""
    names = {"1_before_owner_change": "1 · Before: owner in place", "2_after_recertification": "2 · After owner change + recertification",
             "3_after_revocation_before_closure": "3 · After revocation, closure still blocked", "4_after_closure": "4 · After verified closure"}
    keys = list(views)
    a, b = st.columns(2)
    left = a.selectbox("Permission view (left)", keys, index=0, format_func=lambda k: names.get(k, k))
    right = b.selectbox("Permission view (right)", keys, index=len(keys) - 1, format_func=lambda k: names.get(k, k))
    a.markdown(f"**{names.get(left, left)}**")
    b.markdown(f"**{names.get(right, right)}**")
    with a:
        perm_table(views[left])
    with b:
        perm_table(views[right])
    st.caption("SIMULATED revocation in a synthetic SAP + Microsoft Entra ledger. No SAP system or Microsoft tenant was contacted.")


def render():
    ss = st.session_state
    if ss.get("idv_note"):
        st.success(ss.pop("idv_note"))
    U.badges("SIMULATED", "SYNTHETIC_FIXTURE")
    st.markdown("**Identity & permission lifecycle** — what an agent can reach in SAP, Microsoft Entra and the MCP gateway; what happens to it when its human owner leaves; "
                "and proof that nothing is left behind after retirement. **Revocation here is a simulated ledger change, not a live platform execution.**")
    st.info("Guided demo: pick scenario **H** in the sidebar (agent A012) → 1) *Owner leaves* below → 2) *Reassign & recertify* → 3) *Retirement journey* stages 1-5 "
            "(Stage 3 revokes, Stage 4 rejects, Stage 5 closes) → come back here to scan residual access and sign off. "
            "Or run the one-click recording: **Hands-on simulations → Identity & access → cross platform identity lifecycle**.")
    ids = sorted(a["id"] for a in (U.get("/agents") or []))
    if not ids:
        return
    agent = st.selectbox("Agent", ids, index=ids.index(ss.focus) if ss.focus in ids else 0, key="idv_agent")
    L = U.get(f"/identity/ledger/{agent}", fresh=True)
    ow = U.get("/identity/owners", fresh=True)
    if not L or not ow:
        return
    st.markdown("## 1 · Owner leaves or changes role — no automatic retirement")
    people = {p["id"]: p for p in ow["people"]}
    asg = next((x for x in ow["assignments"] if x["agent_id"] == agent), None)
    ag = next((a for a in U.get("/agents") or [] if a["id"] == agent), {})
    if asg:
        st.markdown(f"Accountable owner of **{agent}**: **{asg['owner_name']}** · person state `{people[asg['owner']]['status']}` · ownership `{asg['status']}` · agent lifecycle `{ag.get('lifecycle_state')}`")
    c1, c2, c3 = st.columns(3)
    U.action_panel("BUSINESS_OWNER records the HR/IAM event; BUSINESS_OWNER reassigns; SECURITY_REVIEWER recertifies.", "Owner must be unavailable before recertification.",
                   "Agent keeps running; delegated access of the leaver is flagged and must be REVOKED or RE-ISSUED.")
    if asg and c1.button("Owner leaves", help="Mark the accountable owner as LEFT"):
        if (r := U.api("POST", "/identity/owner-event", {"person": asg["owner"], "event": "LEFT"}, role="BUSINESS_OWNER")):
            ss.idv_note = f"{len(r['agents_needing_new_owner'])} agent(s) now need a new owner. Retirement triggered: {r['retirement_triggered']}."
            U.refresh(); st.rerun()
    if asg and c2.button("Owner changes role"):
        if U.api("POST", "/identity/owner-event", {"person": asg["owner"], "event": "ROLE_CHANGED"}, role="BUSINESS_OWNER"):
            U.refresh(); st.rerun()
    active = [p for p in ow["people"] if p["status"] == "ACTIVE" and (not asg or p["id"] != asg["owner"])]
    if active:
        new = c3.selectbox("New owner", [p["id"] for p in active], format_func=lambda i: people[i]["name"], key="idv_new")
        if st.button("Reassign ownership", disabled=not asg or asg["status"] != "OWNER_UNAVAILABLE", help="First record that the accountable owner left (button above)."):
            if U.api("POST", "/identity/reassign", {"agent": agent, "new_owner": new}, role="BUSINESS_OWNER"):
                U.refresh(); st.rerun()
    rc = next((x for x in ow["recertifications"] if x["agent_id"] == agent), None)
    if rc and rc["state"] == "OPEN":
        st.warning(f"Access recertification OPEN for {agent}: {len(rc['items'])} active entitlement(s). Reason: {rc['reason']}.")
        if st.button("Recertify access (keep, re-issue the owner's delegation)", disabled=asg is None or asg["status"] != "PENDING_RECERTIFICATION", help="Reassign ownership to an active person first."):
            ent = {e["id"]: e for e in L["view"]}
            dec = {i: ("REISSUE" if ent.get(i, {}).get("flag") else "KEEP") for i in rc["items"]}
            if U.api("POST", "/identity/recertify", {"agent": agent, "decisions": dec}, role="SECURITY_REVIEWER"):
                U.refresh(); st.rerun()
    elif rc:
        st.success(f"Recertified: {rc['reason']}.")
    st.markdown("## 2 · Permission view — SAP · Microsoft Entra · delegated · MCP")
    perm_table(L["view"])
    with st.expander("What retirement would do to each entitlement (read-only preview)"):
        U.df([{"principal": r["principal"], "platform": r["platform"], "scope": r["scope"], "effect": r["effect"]} for r in L["preview"]])
    st.markdown("## 3 · After retirement — residual access and rejected attempts")
    st.caption(f"Residual scan applies once {agent} is retiring or retired. Execution label: `{L['execution']}`.")
    if L["residual"]:
        st.error(f"{len(L['residual'])} residual permission(s) — **closure is blocked (criterion C10)** until the security reviewer revokes them.")
        U.df(L["residual"], ["id", "platform", "type", "principal", "declared", "discovered", "problem"])
        for r in L["residual"]:
            if r["problem"].startswith("ACTIVE") and st.button(f"Revoke {r['id']} (security reviewer)", key=f"orph_{r['id']}"):
                if U.api("POST", "/identity/resolve-orphan", {"entitlement": r["id"], "resolution": "REVOKE"}, role="SECURITY_REVIEWER"):
                    U.refresh(); st.rerun()
    elif ag.get("lifecycle_state") in ("RETIREMENT_IN_PROGRESS", "RETIRED"):
        st.success("Residual scan clean: no active permission remains for this agent.")
    d1, d2 = st.columns(2)
    if d1.button("Simulate undeclared access (tenant drift)", help="Creates a consent that is not in the ALDW inventory, as a tenant scan would find it"):
        if U.api("POST", "/identity/simulate-residual", {"agent": agent}, role="SECURITY_REVIEWER"):
            U.refresh(); st.rerun()
    pick = d2.selectbox("Attempt access with", [r["id"] for r in L["view"] if r["scope"] == "AGENT_SPECIFIC"] or ["—"], key="idv_attempt")
    if d2.button("Attempt access") and pick != "—":
        r = U.api("POST", f"/identity/attempt/{pick}", {}, role="EXEC_OPERATOR")
        if r:
            (st.success if r["result"] == "ACCEPTED" else st.error)(f"{pick}: {r['result']}" + (f" · {r['code']} · {r['msg']}" if r["result"] == "REJECTED" else ""))
    st.markdown("## 4 · Joint IT–business sign-off")
    rs = [r for r in (U.get("/retirements") or []) if r["scope_type"] == "AGENT" and r["target"] == agent]
    if not rs:
        st.caption("No retirement of this agent yet. Start it in the Retirement journey; open the sign-off here, then close in Stage 5.")
    else:
        r = rs[-1]
        so = U.get(f"/identity/signoff/{r['id']}", fresh=True)
        st.markdown(f"Retirement `{r['id']}` · state `{r['state']}`")
        if not so:
            if st.button("Require joint IT + business sign-off for this retirement"):
                if U.api("POST", f"/identity/signoff/{r['id']}/require", {}, role="BUSINESS_OWNER"):
                    U.refresh(); st.rerun()
        else:
            e1, e2 = st.columns(2)
            e1.markdown(f"Business: **{(so['business'] or {}).get('by', 'pending')}**")
            e2.markdown(f"IT / security: **{(so['it'] or {}).get('by', 'pending')}**")
            if e1.button("Business sign-off", disabled=bool(so["business"]), help="Already signed by the business owner."):
                if U.api("POST", f"/identity/signoff/{r['id']}", {"side": "BUSINESS"}, role="BUSINESS_OWNER"):
                    U.refresh(); st.rerun()
            if e2.button("IT sign-off", disabled=bool(so["it"]), help="Already signed by the security reviewer."):
                if U.api("POST", f"/identity/signoff/{r['id']}", {"side": "IT"}, role="SECURITY_REVIEWER"):
                    U.refresh(); st.rerun()
            st.caption("Sign-offs are accepted only on VERIFYING evidence. The independent validator still performs closure in journey Stage 5.")

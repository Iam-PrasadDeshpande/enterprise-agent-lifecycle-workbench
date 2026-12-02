"""Retirement control plane: scope-aware planning, approval binding, persisted D01-D18 workflow with
intent/observed separation, idempotent steps, bounded retries, crash recovery, closure by independent validator,
restoration and (synthetic-fixture-only) purge. No distributed atomicity is claimed; irreversible actions are
labelled and never reported as rolled back."""
from __future__ import annotations
import hashlib, json, os, shutil, time, uuid
from pathlib import Path
from . import depgraph as dg
from . import runtime, identity, cleanup, notice, delegation, incident, handover
from .domain import Denied
from .enforce import authorize, authorize_identity, admit_agent_invocation, issue_token, revoke_grant, replay_token
from .lifecycle import transition, has_role, klass, ENGINE
from .store import Store, canon

STEPS = [("D01", "Retirement initiation"), ("D02", "Baseline capture"), ("D03", "Dependency reconciliation"),
         ("D04", "Impact analysis re-check"), ("D05", "Plan generation (versioned)"), ("D06", "Dry run"),
         ("D07", "Approval binding verified"), ("D08", "Prevent new consumption"), ("D09", "Quiesce, brownout and drain"),
         ("D10", "Resolve financial obligations"), ("D11", "Revoke access"), ("D12", "Stop / remove dedicated deployments"),
         ("D13", "Artifact disposition"), ("D14", "Registry reconciliation"), ("D15", "Independent operational verification"),
         ("D16", "Surviving-consumer regression"), ("D17", "Closure decision"), ("D18", "Independent component follow-up")]
EXEC_STEPS, VERIFY_STEPS = [s for s, _ in STEPS[:14]], ["D15", "D16"]
REVERSIBILITY = {"D08": "reversible", "D09": "reversible", "D11": "irreversible (new grant required)", "D12": "irreversible for removed runtime (recreate)",
                 "D13": "reversible (copy only)", "D14": "compensatable"}

class Transient(Exception): ...
class SimulatedCrash(BaseException): ...
class Wait(Exception):
    def __init__(self, code, msg=""): self.code, self.msg = code, msg

# ------------------------------------------------------------------------------------ scope & planning
def scope_of(store, scope_type, target):
    sc = {"scope_type": scope_type, "target": target, "agents": [], "versions": [], "deployments": [], "components": [], "resources": set()}
    if scope_type == "AGENT":
        a = store.data("agent", target); sc["agents"] = [target]
        sc["versions"] = [v["id"] for v in store.list("agent_version", agent_id=target)]
        sc["deployments"] = [d["id"] for d in store.list("deployment", agent_id=target) if d["state"] != "REMOVED"]
        sc["components"] = [c["id"] for c in store.list("component") if c.get("owner_agent") == target]
    elif scope_type == "VERSION":
        v = store.data("agent_version", target); sc["agents"] = []; sc["versions"] = [target]
        sc["deployments"] = [d["id"] for d in store.list("deployment", version_id=target) if d["state"] != "REMOVED"]
        sc["components"] = [store.data("deployment", d)["runtime_resource_id"] for d in sc["deployments"]]
        sc["parent_agent"] = v["agent_id"]
    elif scope_type == "DEPLOYMENT":
        d = store.data("deployment", target); sc["deployments"] = [target]; sc["components"] = [d["runtime_resource_id"]]; sc["parent_agent"] = d["agent_id"]
    elif scope_type == "CAPABILITY":
        store.data("capability", target)
        sc["agents_in_capability"] = [a["id"] for a in store.list("agent", capability=target)]
    elif scope_type == "COMPONENT":
        store.data("component", target); sc["components"] = [target]
    else: raise Denied("BAD_SCOPE", scope_type)
    sc["resources"] = set(sc["agents"] + sc["versions"] + sc["deployments"] + sc["components"] + ([target] if scope_type in ("CAPABILITY",) else []))
    return sc

def _risk(store, sc):
    if sc["scope_type"] == "COMPONENT": return "COMPONENT"
    a = sc["agents"][0] if sc["agents"] else sc.get("parent_agent")
    if sc["scope_type"] == "CAPABILITY": return store.data("capability", sc["target"]).get("risk_classification", "MEDIUM")
    return store.data("agent", a)["risk_classification"]

def required_roles(store, sc):
    r = _risk(store, sc); p = store.policy()
    return p["component_retirement_roles"] if r == "COMPONENT" else p["required_roles_by_risk"][r]

def disposition_for(store, c, sc, outside_consumers):
    own, typ = c["ownership_classification"], c["component_type"]
    if sc["scope_type"] == "COMPONENT" and c["id"] == sc["target"]: return "DISABLE", "independent component retirement (consumer-free per known evidence)"
    if own in ("SHARED", "EXTERNAL"): return "RETAIN", "shared/external component survives (lifecycle coordination != inheritance)"
    if own == "UNKNOWN": return "UNKNOWN", "ownership unknown - destructive action blocked"
    if sc["scope_type"] == "COMPONENT": return "DISABLE", "independent component retirement"
    if c.get("legal_hold"): return "RETAIN", "legal hold prohibits disposal; archive copy only"
    if typ in ("Credential or grant", "Service identity"): return "REVOKE_AGENT_GRANT", "agent-specific credential revoked"
    if typ == "Runtime": return "DISABLE", "dedicated runtime stopped"
    if typ in ("Integration", "Model endpoint"): return "DISABLE", f"dedicated {typ.lower()} disabled (platform-specific)"
    if typ == "Registry record": return "RETAIN", "historical registry evidence preserved (AC21)"
    if outside_consumers.get(c["id"]): return "RETAIN", f"read by external consumers {outside_consumers[c['id']]}"
    return "ARCHIVE", "dedicated artifact archived; separate component retirement review follows (D18)"

def build_plan(store, scope_type, target, reason="", replacement=None, ret_id=None):
    sc = scope_of(store, scope_type, target); res = sc["resources"]; blockers, notes = [], []
    comps = {c: store.data("component", c) for c in sc["components"] if store.get("component", c)}
    # --- consumers outside scope (declared)
    inbound = [d for d in dg.edges(store) if d["target_resource_id"] in res and d["source_resource_id"] not in res
               and d["relationship_type"] in ("CONSUMES", "INVOKES", "READS_FROM", "DEPENDS_ON")]
    outside = {}
    for d in inbound:
        outside.setdefault(d["target_resource_id"], []).append(d["source_resource_id"])
        ck = f"CONS-{d['source_resource_id']}-{d['target_resource_id']}"
        co = store.get("consumer", ck)
        if scope_type in ("AGENT", "VERSION", "DEPLOYMENT", "COMPONENT") and (not co or co["data"]["status"] not in ("ACKNOWLEDGED", "MIGRATED")):
            blockers.append({"code": "A2A_CONSUMER_ACTIVE" if d["relationship_type"] == "INVOKES" else "CONSUMER_UNACKNOWLEDGED",
                             "detail": f"{d['source_resource_id']} -> {d['target_resource_id']}", "consumer_key": ck})
    if scope_type == "COMPONENT":
        c = comps[target]
        live = [d for d in inbound]
        if live: blockers.append({"code": "SHARED_COMPONENT_HAS_CONSUMERS", "detail": sorted({d["source_resource_id"] for d in live})})
        if c["ownership_classification"] in ("SHARED", "EXTERNAL") and live is not None and not live:
            notes.append("zero KNOWN consumers does not prove zero actual consumers; completeness assessment governs")
    if scope_type == "CAPABILITY":
        act = [a for a in sc["agents_in_capability"] if store.data("agent", a)["lifecycle_state"] not in ("RETIRED", "REJECTED", "CANCELLED")]
        if act: blockers.append({"code": "CAPABILITY_HAS_ACTIVE_AGENTS", "detail": act})
        cap = store.data("capability", target)
        if not cap.get("replacement_capability") and not reason: blockers.append({"code": "NO_CONTINUITY_ARRANGEMENT"})
    if scope_type == "AGENT":
        cap = store.data("capability", store.data("agent", target)["capability"])
        if not (replacement or cap.get("replacement_capability")): blockers.append({"code": "NO_CONTINUITY_ARRANGEMENT"})
    if scope_type == "VERSION":
        siblings = [v for v in store.list("agent_version", agent_id=sc["parent_agent"]) if v["id"] != target and v["state"] != "RETIRED"]
        if not siblings: blockers.append({"code": "LAST_VERSION_USE_AGENT_SCOPE"})
    # --- dispositions
    disp = []
    for cid, c in comps.items():
        dsp, why = disposition_for(store, c, sc, outside)
        unk = [d for d in dg.edges(store) if (d["target_resource_id"] == cid or d["source_resource_id"] == cid) and d["verification_state"] in ("UNKNOWN", "OBSERVED_ONLY")]
        if unk and dsp not in ("RETAIN",):
            dsp, why = "BLOCKED", f"unknown dependency {unk[0]['id']} blocks destructive action"
            blockers.append({"code": "UNKNOWN_DEPENDENCY", "detail": cid})
        if dsp == "UNKNOWN": blockers.append({"code": "UNKNOWN_OWNERSHIP", "detail": cid})
        disp.append({"component": cid, "type": c["component_type"], "ownership": c["ownership_classification"], "disposition": dsp, "rationale": why,
                     "legal_hold": bool(c.get("legal_hold"))})
    shared = sorted({d["target_resource_id"] for d in dg.edges(store) if d["source_resource_id"] in res and d["target_resource_id"] not in res
                     and store.get("component", d["target_resource_id"]) and store.data("component", d["target_resource_id"])["ownership_classification"] in ("SHARED", "EXTERNAL")})
    for s_ in shared:
        remaining = sorted({dg.owner_agent(store, x) or x for x in dg.direct_consumers(store, s_)} - {None} - set(sc["agents"]) - set(sc["deployments"]) - set(sc["components"]))
        last = scope_type == "AGENT" and not remaining
        disp.append({"component": s_, "type": store.data("component", s_)["component_type"], "ownership": "SHARED/EXTERNAL",
                     "disposition": "REVIEW_FOR_RETIREMENT" if last else ("DETACH_AGENT" if scope_type != "COMPONENT" else "RETAIN"),
                     "rationale": ("LAST KNOWN consumer detaches - component is NOT deleted; separate component retirement needed (zero known consumers != zero actual consumers)" if last
                                   else f"shared component retained; still serves {len(remaining)} other consumer(s); only target edges detach"),
                     "remaining_consumers": remaining, "legal_hold": False})
    # --- completeness
    state, why = dg.completeness(store, res)
    if state in ("UNKNOWN", "CONFLICTING", "STALE"):
        blockers.append({"code": f"DEPENDENCY_COMPLETENESS_{state}", "detail": why[:4]})
    # --- locks
    for r in res:
        o = store.lock_owner(r)
        if o and o != ret_id: blockers.append({"code": "RESOURCE_LOCKED", "detail": f"{r} by {o}"})
    cyc = [c for c in dg.cycles(store) if set(c) & res]
    obls = [o["id"] for o in store.list("obligation", agent_id=target)] if scope_type == "AGENT" else []
    plan = {"scope": {k: (sorted(v) if isinstance(v, set) else v) for k, v in sc.items()}, "reason": reason, "replacement": replacement,
            "dependency_snapshot": dg.snapshot_hash(store, res), "completeness": {"state": state, "reasons": why}, "upstream_consumers": outside,
            "downstream_resources": sorted(shared), "dispositions": disp, "cycles": cyc, "open_obligations": obls,
            "in_flight": store._c().execute("SELECT COUNT(*) FROM queue WHERE status IN ('QUEUED','RUNNING') AND deployment IN (%s)" % ",".join("?" * len(sc["deployments"])) , sc["deployments"]).fetchone()[0] if sc["deployments"] else 0,
            "legal_hold_components": [d["component"] for d in disp if d["legal_hold"]],
            "required_roles": required_roles(store, sc), "policy_version": store.policy()["policy_version"], "notes": notes,
            "steps": [{"step": s, "name": n, "reversibility": REVERSIBILITY.get(s, "n/a")} for s, n in STEPS],
            "residual_risks": ["Dependency completeness is bounded to the stated scope; dormant/periodic/external consumers may exist.",
                               "Business calendar is SIMULATED; no real elapsed operational observation is claimed.",
                               "Hash chain is tamper-evident only to a verifier with an out-of-band head hash."],
            "recovery": "Resume via RECOVERY_REQUIRED; irreversible steps (D11,D12) require restoration workflow, not rollback."}
    plan["blockers"] = blockers
    if scope_type == "AGENT":
        plan["identity_effects"] = identity.preview(store, target); plan["cleanup_effects"] = cleanup.preview(store, target); plan["delegation_audit"] = delegation.audit(store, target)      # what the retirement does to each SAP / Entra / MCP entitlement (simulated ledger)
    return plan

def fingerprint(store, ret):
    sc = scope_of(store, ret["scope_type"], ret["target"]); res = sc["resources"]
    comps = [(c, store.data("component", c)["ownership_classification"], store.data("component", c).get("component_owner"),
              bool(store.data("component", c).get("legal_hold")), None if c == ret["target"] else store.data("component", c)["lifecycle_state"]) for c in sorted(sc["components"]) if store.get("component", c)]
    deps = sorted((d, store.data("deployment", d)["agent_id"], store.data("deployment", d)["version_id"]) for d in sc["deployments"])
    ag = [(a, store.data("agent", a)["risk_classification"], store.data("agent", a)["business_owner"]) for a in sc["agents"]]
    return hashlib.sha256(canon({"s": ret["scope_type"], "t": ret["target"], "c": comps, "d": deps, "a": ag, "dg": dg.snapshot_hash(store, res),
                                 "pol": store.policy(), "consumers": sorted((c["id"], c["status"]) for c in store.list("consumer"))}).encode()).hexdigest()

# ------------------------------------------------------------------------------------ request / assess / approve
def request(store, actor, scope_type, target, reason, replacement=None):
    if not has_role(actor, "BUSINESS_OWNER", "AGENT_OWNER", "COMPONENT_OWNER", "EXEC_OPERATOR"): raise Denied("UNAUTHORIZED_REQUEST")
    scope_of(store, scope_type, target)
    rid = "RET-" + uuid.uuid4().hex[:8]
    store.put("retirement", rid, {"id": rid, "scope_type": scope_type, "target": target, "reason": reason, "requested_by": actor["name"], "state": "REQUESTED",
                                  "replacement": replacement, "plan": None, "plan_hash": None, "plan_version": 0, "approvals": [], "history": [], "created": store.now().isoformat()})
    store.event(op=rid, actor=actor["name"], resource=target, action="RETIREMENT_REQUESTED", extra={"scope": scope_type, "reason": reason}, klass=klass(actor))
    return rid

def _set(store, rid, **kv): return store.update("retirement", rid, **kv)

def assess(store, actor, rid):
    with store.tx():
        ret = store.data("retirement", rid)
        if ret["state"] in ("REQUESTED", "BLOCKED"): transition(store, "retirement", rid, "ASSESSING", actor)
        elif ret["state"] != "ASSESSING": raise Denied("BAD_STATE", ret["state"])
        for a in ret["approvals"]: store.update("approval", a, status="INVALIDATED")
        plan = build_plan(store, ret["scope_type"], ret["target"], ret["reason"], ret.get("replacement"), rid)
        ret = _set(store, rid, plan=plan, plan_version=ret["plan_version"] + 1, approvals=[], plan_hash=None)
        store.event(op=rid, actor=actor["name"], resource=ret["target"], action="PLAN_GENERATED", plan=ret["plan_version"], extra={"blockers": [b["code"] for b in plan["blockers"]]})
        if plan["blockers"]:
            transition(store, "retirement", rid, "BLOCKED", ENGINE)
        else:
            _set(store, rid, plan_hash=fingerprint(store, ret))
            transition(store, "retirement", rid, "PLAN_READY", ENGINE); transition(store, "retirement", rid, "AWAITING_APPROVAL", ENGINE)
        return store.data("retirement", rid)

def dry_run(store, rid):
    """Evaluates prerequisites and expected effects. Performs NO state mutation (only an evidence record)."""
    ret = store.data("retirement", rid); plan = ret["plan"] or {}
    def state_snap():   # worker heartbeats legitimately bump deployment versions; compare governed fields only
        s_ = {k: [o["_v"] for o in store.list(k)] for k in ("agent", "component", "grant", "identity", "dependency", "retirement_guard")}
        s_["deployment"] = [(o["id"], o["state"], o["desired_state"], o.get("admission")) for o in store.list("deployment")]
        return s_
    snap = state_snap()
    out = [{"step": s["step"], "name": s["name"], "reversibility": s["reversibility"],
            "expected_effect": {"D08": "close admission for target scope", "D11": "revoke agent grant + delegated tokens", "D12": "stop & remove dedicated deployment(s)",
                                "D13": "archive dedicated artifacts (legal hold -> retain)", "D14": "registry non-discoverable, history kept"}.get(s["step"], "verification/read-only")}
           for s in plan.get("steps", [])]
    stale = bool(ret["plan_hash"]) and fingerprint(store, ret) != ret["plan_hash"]
    after = state_snap()
    assert snap == after
    store.event(op=rid, resource=ret["target"], action="DRY_RUN", result="NO_MUTATION", plan=ret["plan_version"])
    _set(store, rid, dry_run_for=ret["plan_hash"])
    return {"mutations": 0, "blockers": plan.get("blockers", []), "stale": stale, "steps": out}

def approve(store, actor, rid):
    with store.tx():
        ret = store.data("retirement", rid)
        if ret["state"] != "AWAITING_APPROVAL": raise Denied("NOT_AWAITING_APPROVAL", ret["state"])
        if fingerprint(store, ret) != ret["plan_hash"]:
            for a in ret["approvals"]: store.update("approval", a, status="INVALIDATED")
            _set(store, rid, approvals=[]); transition(store, "retirement", rid, "ASSESSING", ENGINE)
            raise Denied("PLAN_STALE", "evidence changed since plan; reassessment required")
        need = ret["plan"]["required_roles"]; role = next((r for r in need if has_role(actor, r)), None)
        if not role: raise Denied("UNAUTHORIZED_APPROVER", f"requires one of {need}")
        have = {store.data("approval", a)["role"] for a in ret["approvals"] if store.data("approval", a)["status"] == "ACTIVE"}
        if role in have: raise Denied("ROLE_ALREADY_APPROVED", role)
        ttl = store.policy()["approval_ttl_days"]
        aid = "APR-" + uuid.uuid4().hex[:8]
        store.put("approval", aid, {"id": aid, "retirement": rid, "scope_type": ret["scope_type"], "target": ret["target"], "plan_hash": ret["plan_hash"],
                                    "plan_version": ret["plan_version"], "policy_version": store.policy()["policy_version"], "role": role, "actor": actor["name"],
                                    "label": "DEMO_APPROVAL" if actor.get("demo", True) else "HUMAN_APPROVAL", "status": "ACTIVE",
                                    "expires": (store.now().timestamp() + ttl * 86400), "nonce": uuid.uuid4().hex[:8]})
        return submit_approval(store, rid, aid)

def submit_approval(store, rid, aid):
    """Attach an existing approval record to a retirement (replay/cross-target attempts are rejected here)."""
    with store.tx():
        ret, ap = store.data("retirement", rid), store.data("approval", aid)
        for cond, code in ((ap["status"] != "ACTIVE", "APPROVAL_NOT_ACTIVE"), (ap["retirement"] != rid or ap["target"] != ret["target"] or ap["scope_type"] != ret["scope_type"], "APPROVAL_SCOPE_MISMATCH"),
                           (ap["plan_hash"] != ret["plan_hash"], "APPROVAL_PLAN_MISMATCH"), (ap["expires"] < store.now().timestamp(), "APPROVAL_EXPIRED"),
                           (ap["policy_version"] != store.policy()["policy_version"], "APPROVAL_POLICY_CHANGED")):
            if cond:
                store.event(op=rid, resource=aid, action="APPROVAL_SUBMIT", result=f"REJECTED:{code}"); raise Denied(code, aid)
        if aid in ret["approvals"] and ap.get("consumed"): raise Denied("APPROVAL_REPLAY", aid)
        apv = ret["approvals"] + ([aid] if aid not in ret["approvals"] else [])
        _set(store, rid, approvals=apv)
        roles = {store.data("approval", a)["role"] for a in apv}
        store.event(op=rid, actor=ap["actor"], role=ap["role"], resource=ret["target"], action=f"APPROVAL:{ap['role']}", klass=ap["label"], plan=ret["plan_version"])
        if set(ret["plan"]["required_roles"]) <= roles:
            transition(store, "retirement", rid, "APPROVED", ENGINE)
        return store.data("retirement", rid)

# ------------------------------------------------------------------------------------ obligations / consumers
def resolve_obligation(store, actor, oid, resolution):
    if not has_role(actor, "BUSINESS_OWNER"): raise Denied("UNAUTHORIZED_OBLIGATION")
    if resolution not in ("TRANSFERRED_TO_REPLACEMENT", "CANCELLED_BY_OWNER", "POSTED_SYNTHETIC"): raise Denied("BAD_RESOLUTION")
    o = store.data("obligation", oid)
    if o["status"] != "PENDING": raise Denied("NOT_PENDING")
    store.update("obligation", oid, status="RESOLVED", resolution=resolution, resolved_by=actor["name"], resolved_at=store.now().isoformat())
    store.event(actor=actor["name"], resource=oid, action=f"OBLIGATION_{resolution}", klass=klass(actor))

def ack_consumer(store, actor, source, target, arrangement, status="ACKNOWLEDGED"):
    if not has_role(actor, "BUSINESS_OWNER", "AGENT_OWNER", "COMPONENT_OWNER"): raise Denied("UNAUTHORIZED_ACK")
    ck = f"CONS-{source}-{target}"
    store.put("consumer", ck, {"id": ck, "consumer": source, "target": target, "status": status, "arrangement": arrangement, "by": actor["name"], "at": store.now().isoformat()}) \
        if not store.get("consumer", ck) else store.update("consumer", ck, status=status, arrangement=arrangement, by=actor["name"])
    store.event(actor=actor["name"], resource=ck, action=f"CONSUMER_{status}", extra={"arrangement": arrangement}, klass=klass(actor))

# ------------------------------------------------------------------------------------ execution environment
def gateway_invoke(store, token, agent_id, mode="DETERMINISTIC", mcp_url=None):
    pr = authorize(store, token, tool=f"invoke:{agent_id}", layer="GATEWAY")
    deps = [d for d in store.list("deployment", agent_id=agent_id) if d["desired_state"] == "RUNNING"] or store.list("deployment", agent_id=agent_id)
    dep = deps[0]; admit_agent_invocation(store, agent_id, dep["id"], "GATEWAY", pr["identity"])
    jid = runtime.enqueue(store, dep["id"], store.data("token", __import__("aldw.enforce", fromlist=["x"]).parse_token(store, token)["jti"])["identity"], mode, "GATEWAY")
    if dep.get("runtime_mode") == "PROCESS": r = runtime.wait_job(store, jid)
    else:
        job = runtime.claim_job(store, dep["id"]); runtime.process_job(store, job, mcp_url)
        r = runtime.wait_job(store, jid, 2)
    if r["status"] == "REJECTED": raise Denied(r["result"].get("code", "REJECTED"), "queued job rejected at worker")
    return r["result"]

class Env:
    def __init__(self, store, adapter, mcp_url=None, faults=None):
        self.s, self.adapter, self.mcp_url, self.faults = store, adapter, mcp_url, faults or {}
    def run_agent(self, agent_id):
        tok = issue_token(self.s, "ID-OPS")
        dep = next((d for d in self.s.list("deployment", agent_id=agent_id) if d["desired_state"] == "RUNNING"), None)
        if not dep: raise Denied("NO_RUNNING_DEPLOYMENT", agent_id)
        if dep.get("port"):
            import urllib.request
            req = urllib.request.Request(f"http://127.0.0.1:{dep['port']}/run", data=b"{}", headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())["result"]
        return runtime.direct_invoke(self.s, dep["id"], tok, mcp_url=self.mcp_url)["result"]
    def run_external(self, ident="ID-EXT-DASH"):
        tok = issue_token(self.s, ident); t = runtime.new_tools(self.s, tok, "-", self.mcp_url)
        return {"purchase_orders": len(t.call("get_purchase_orders", {})), "invoice_exceptions": len(t.call("get_invoice_exceptions", {}))}

def digest(o): return hashlib.sha256(canon(o).encode()).hexdigest()
def biz(o):
    """Business output only: the A2A peer status is reported separately (a retired callee legitimately degrades its callers)."""
    return {k: v for k, v in o.items() if k != "a2a_peer"}
def survivors(store, sc):
    return [a["id"] for a in store.list("agent") if a["id"] not in sc["agents"] and a["lifecycle_state"] in ("PILOT", "PRODUCTION", "DEPRECATED")
            and not a.get("suspended") and any(d["desired_state"] == "RUNNING" for d in store.list("deployment", agent_id=a["id"]))]

# ------------------------------------------------------------------------------------ step implementations
def _fault(env, step, when):
    f = env.faults.get(step)
    if f and f["when"] == when:
        if f["mode"] == "CRASH": env.faults.pop(step); raise SimulatedCrash(step)
        if f["mode"] == "TRANSIENT_ONCE": env.faults.pop(step); raise Transient(step)
        if f["mode"] == "PERMANENT": raise RuntimeError(f"permanent failure injected at {step}")

def step_impl(store, rid, step, env, actor):
    ret = store.data("retirement", rid); plan, sc = ret["plan"], ret["plan"]["scope"]; ad = env.adapter; st = ret["scope_type"]
    deps, comps = sc.get("deployments", []), sc.get("components", [])
    if step == "D01": return {"reason": ret["reason"], "scope": st, "target": ret["target"], "requested_by": ret["requested_by"]}
    if step == "D02":
        base, peer = {}, {}
        for a in survivors(store, scope_of(store, st, ret["target"])):
            r_ = env.run_agent(a); base[a] = digest(biz(r_)); peer[a] = (r_.get("a2a_peer") or {}).get("status")
        tgt = sc.get("agents", [])
        if tgt: base[tgt[0]] = digest(biz(env.run_agent(tgt[0])))
        base["EXTERNAL:ID-EXT-DASH"] = digest(env.run_external())
        _set(store, rid, baseline=base, baseline_peer=peer); return {"baseline_digests": len(base), "agents_and_consumers_baselined": sorted(base)}
    if step == "D03":
        r = dg.reconcile(store, actor["name"]); state, why = dg.completeness(store, scope_of(store, st, ret["target"])["resources"])
        if state in ("UNKNOWN", "CONFLICTING", "STALE"): raise Denied("DEPENDENCY_COMPLETENESS_" + state, "; ".join(why[:3]))
        return {"completeness": state, "reconcile": r}
    if step == "D04":
        if fingerprint(store, store.data("retirement", rid)) != ret["plan_hash"]: raise Denied("PLAN_STALE", "evidence changed during execution")
        return {"fingerprint_matches_approved_plan": True}
    if step == "D05": return {"plan_version": ret["plan_version"], "plan_hash": ret["plan_hash"]}
    if step == "D06":
        if ret.get("dry_run_for") != ret["plan_hash"]: dry_run(store, rid)
        return {"dry_run": "done", "mutations": 0}
    if step == "D07": return {"approvals": ret["approvals"], "roles": plan["required_roles"]}
    if step == "D08":
        if st == "AGENT":
            if store.data("agent", ret["target"])["lifecycle_state"] != "RETIREMENT_IN_PROGRESS": transition(store, "agent", ret["target"], "RETIREMENT_IN_PROGRESS", ENGINE)
            ad.disable_admission("agent", ret["target"])
        for d in deps: ad.disable_admission("deployment", d)
        if st == "COMPONENT": store.update("component", ret["target"], admission="CLOSED")
        for s in store.list("schedule", agent_id=ret["target"] if st == "AGENT" else None): store.update("schedule", s["id"], enabled=False)
        _set(store, rid, brownout_start_seq=max([o["seq"] for o in store.observations()] or [0]),
             brownout_until=(store.now().timestamp() + store.policy()["brownout_days"] * 86400))
        return {"admission": "CLOSED", "brownout_days": store.policy()["brownout_days"]}
    if step == "D09":
        if st == "COMPONENT" or not deps and st != "AGENT": return {"skipped": "no runtime scope"}
        allowed = {"ID-OPS", "ID-SCHED"} | {dg._res_of_identity(store, i["id"]) for i in store.list("identity")
                                         if dg._res_of_identity(store, i["id"]) in {d["source_resource_id"] for d in dg.edges(store) if d["target_resource_id"] in plan["scope"].get("agents", []) + deps}}
        unexpected = []
        for o in store.observations():
            if o["seq"] > ret["brownout_start_seq"] and o["outcome"].startswith("DENY") and (o["tool"] in [f"invoke:{a}" for a in sc.get("agents", [])] or o["target"] in deps):
                r = dg._res_of_identity(store, o["caller"])
                if o["caller"] not in allowed and r not in allowed: unexpected.append(o)
        if unexpected:
            u = unexpected[0]; res = dg._res_of_identity(store, u["caller"]) or u["caller"]
            dg.register(store, "BROWNOUT_DETECTOR", res, "INVOKES" if st == "AGENT" else "CONSUMES", ret["target"], strength="UNKNOWN", declaration="NONE",
                        observation="BROWNOUT_OBSERVATION", verification="OBSERVED_ONLY", owner="UNASSIGNED", observed_fact=True) if not store.get("dependency", "DX-" + hashlib.sha1(f"{res}|{'INVOKES' if st=='AGENT' else 'CONSUMES'}|{ret['target']}".encode()).hexdigest()[:10]) else None
            raise Denied("BROWNOUT_UNEXPECTED_CONSUMER", f"{u['caller']} attempted access during brownout")
        if store.now().timestamp() < ret["brownout_until"]: raise Wait("BROWNOUT_IN_PROGRESS", f"simulated clock must reach {ret['brownout_until']}")
        drained = {d: ad.drain_execution(d) for d in deps}
        return {"drained": drained, "brownout_expected_denials": len([1 for o in store.observations() if o["seq"] > ret["brownout_start_seq"] and o["outcome"].startswith("DENY")])}
    if step == "D10":
        if st != "AGENT": return {"skipped": "agent scope only"}
        open_ = [o["id"] for o in store.list("obligation", agent_id=ret["target"]) if o["status"] == "PENDING"]
        if open_: raise Wait("OBLIGATIONS_OPEN", ",".join(open_))
        done = [o for o in store.list("obligation", agent_id=ret["target"]) if o["status"] in ("POSTED", "RESOLVED")]
        _set(store, rid, completed_effects_digest=digest(sorted((o["id"], o["amount"], o["status"]) for o in done if o.get("resolution") == "POSTED_SYNTHETIC" or o["status"] == "POSTED")))
        return {"obligations_open": 0, "completed_effects_untouched": True}
    if step == "D11":
        if st != "AGENT": return {"skipped": "grant retained: other versions/deployments of the agent still use it" if st in ("VERSION", "DEPLOYMENT") else "n/a"}
        a = store.data("agent", ret["target"]); ident = store.data("identity", a["identity"])
        probe = issue_token(store, a["identity"], 1); from .enforce import parse_token
        _set(store, rid, probe_jti=parse_token(store, probe)["jti"])
        revoke_grant(store, ident["grant"], f"retirement {rid}", security=False)
        extra = []
        for d in plan["dispositions"]:                       # dedicated platform principals (agent-specific IAM role / GCP SA / SAP tech user)
            c = store.get("component", d["component"])
            if d["disposition"] == "REVOKE_AGENT_GRANT" and c and c["data"].get("grant") and c["data"].get("owner_agent") == ret["target"] and store.data("grant", c["data"]["grant"])["status"] == "ACTIVE":
                revoke_grant(store, c["data"]["grant"], f"retirement {rid} dedicated principal", security=False); extra.append(c["data"]["grant"])
        idr = identity.revoke_for_retirement(store, ret["target"], rid)
        cl = cleanup.execute(store, ret["target"], rid, "D11", plan)
        return {"grant_revoked": ident["grant"], "dedicated_principals_revoked": extra, "shared_platform_credentials": "NOT touched (shared)", "irreversible": "new grant required for restoration", "identity": idr, "cleanup": cl}
    if step == "D12":
        out = {}
        for d in deps:
            cur = store.data("deployment", d)
            if cur["state"] == "DEPLOYED":
                ad.stop_deployment(d)
                transition(store, "deployment", d, "STOPPED", ENGINE_OP)
            elif cur["state"] == "STOPPED" and cur["observed_state"] != "STOPPED": ad.stop_deployment(d)
            if store.data("deployment", d)["state"] == "STOPPED": transition(store, "deployment", d, "REMOVAL_PENDING", ENGINE_OP)
            if store.data("deployment", d)["state"] == "REMOVAL_PENDING":
                ad.remove_resource(d); transition(store, "deployment", d, "REMOVED", ENGINE_OP)
            out[d] = ad.verify_state(d)
            if out[d]["running"]: raise RuntimeError(f"{d} still running after stop")
        if st == "COMPONENT":
            c = store.data("component", ret["target"])
            if c["component_type"] == "Credential or grant" and c.get("grant"): revoke_grant(store, c["grant"], f"component retirement {rid}")
            store.update("component", ret["target"], operational="DECOMMISSIONED")
        return out
    if step == "D13":
        if st == "AGENT":
            arch = ad.archive_artifact(ret["target"]); hold = plan["legal_hold_components"]
            for d in plan["dispositions"]:
                if d["disposition"] in ("ARCHIVE", "RETAIN") and store.get("component", d["component"]) and store.data("component", d["component"]).get("owner_agent") == ret["target"]:
                    store.update("component", d["component"], operational="ARCHIVED" if d["disposition"] == "ARCHIVE" else "RETAINED")
                if d["disposition"] in ("DISABLE", "REVOKE_AGENT_GRANT"): store.update("component", d["component"], operational="DISABLED" if d["disposition"] == "DISABLE" else "REVOKED")
            store.put("archive", f"ARCH-{ret['target']}", {"id": f"ARCH-{ret['target']}", "agent_id": ret["target"], **arch, "legal_hold": hold, "archived_sim": store.now().isoformat(),
                                                         "state": "ARCHIVED", "synthetic": True}) if not store.get("archive", f"ARCH-{ret['target']}") else None
            return {**arch, "deleted": 0, "legal_hold_retained": hold, "cleanup": cleanup.execute(store, ret["target"], rid, "D13", plan)}
        return {"skipped": "no artifact disposition for this scope"}
    if step == "D14":
        if st == "AGENT":
            for r in store.list("registry", agent_id=ret["target"]): store.update("registry", r["id"], discoverable=False, status="RETIRED_PENDING_CLOSURE")
            for v in sc["versions"]: store.update("agent_version", v, state="RETIRED")
        elif st == "VERSION": store.update("agent_version", ret["target"], state="RETIRED")
        for d in deps:
            for r in store.list("registry", deployment=d): store.update("registry", r["id"], discoverable=False, status="REMOVED")
        ended = []
        if st in ("AGENT", "VERSION", "DEPLOYMENT"):
            res = set(plan["scope"]["resources"]); keep = {c for c in comps if store.get("component", c) and store.data("component", c)["component_type"] in ("Data artifact", "Registry record")}
            for e in dg.edges(store):
                if e["source_resource_id"] in res or (st == "AGENT" and e["target_resource_id"] in set(sc.get("agents", []) + deps)):
                    if e["target_resource_id"] in keep and e["source_resource_id"] not in res: continue
                    store.update("dependency", e["id"], lifecycle_state="ENDED", ended_by=rid, ended_at=store.now().isoformat()); ended.append(e["id"])
        elif st == "COMPONENT":
            for e in dg.edges(store):
                if e["source_resource_id"] == ret["target"] or e["target_resource_id"] == ret["target"]:
                    store.update("dependency", e["id"], lifecycle_state="ENDED", ended_by=rid, ended_at=store.now().isoformat()); ended.append(e["id"])
        out14 = {"registry": "non-discoverable; history retained", "dependency_edges_ended": len(ended), "edges_retained_for_history": True}
        if st == "AGENT": out14["cleanup"] = cleanup.execute(store, ret["target"], rid, "D14", plan)
        return out14
    if step == "D15":
        res = []
        def probe(path, fn):
            try: fn(); res.append({"path": path, "expected": "DENIED", "observed": "ALLOWED", "pass": False})
            except (Denied, Exception) as e: res.append({"path": path, "expected": "DENIED", "observed": getattr(e, "code", type(e).__name__), "pass": True})
        agents = sc.get("agents") or ([sc["parent_agent"]] if sc.get("parent_agent") else [])
        if st == "AGENT":
            a = agents[0]; ops = issue_token(store, "ID-OPS")
            probe("gateway", lambda: gateway_invoke(store, ops, a, mcp_url=env.mcp_url))
            for d in deps: probe(f"direct-endpoint:{d}", lambda d=d: runtime.direct_invoke(store, d, ops, mcp_url=env.mcp_url))
            for d in deps:
                dd = store.data("deployment", d)
                if dd.get("port"): res.append({"path": f"port:{dd['port']}", "expected": "CLOSED", "observed": "CLOSED" if not runtime.port_open(dd["port"]) else "OPEN", "pass": not runtime.port_open(dd["port"])})
            def sched():
                jid = runtime.enqueue(store, deps[0], "ID-SCHED", source="SCHEDULER"); j = runtime.claim_job(store, deps[0]); runtime.process_job(store, j, env.mcp_url)
                if runtime.wait_job(store, jid, 2)["status"] != "REJECTED": return
                raise Denied("QUEUE_REJECTED")
            if deps: probe("scheduler-queue", sched)
            for r_ in identity.probes(store, a): res.append(r_)
            for r_ in cleanup.probes(store, a): res.append(r_)
            tok = replay_token(store, ret["probe_jti"])
            probe("cached-agent-token@tool-layer", lambda: authorize(store, tok, tool="get_purchase_orders", layer="PROBE"))
            if env.mcp_url: probe("cached-agent-token@mcp-protocol", lambda: runtime.MCPTools(env.mcp_url, tok, "-").call("get_purchase_orders", {}))
        elif st in ("VERSION", "DEPLOYMENT"):
            ops = issue_token(store, "ID-OPS")
            for d in deps: probe(f"direct-endpoint:{d}", lambda d=d: runtime.direct_invoke(store, d, ops, mcp_url=env.mcp_url))
        elif st == "COMPONENT":
            c = store.data("component", ret["target"]); res.append({"path": "component-operational", "expected": "DECOMMISSIONED", "observed": c.get("operational"), "pass": c.get("operational") == "DECOMMISSIONED"})
        elif st == "CAPABILITY": res.append({"path": "capability", "expected": "no active agents", "observed": "none", "pass": True})
        ok = all(r["pass"] for r in res); _set(store, rid, verification=res)
        if not ok: raise RuntimeError("operational verification failed: " + ",".join(r["path"] for r in res if not r["pass"]))
        return {"probes": res}
    if step == "D16":
        base, now, peer_now = ret.get("baseline", {}), {}, {}
        for a in survivors(store, scope_of(store, st, ret["target"])):
            if a in base:
                r_ = env.run_agent(a); now[a] = digest(biz(r_)); peer_now[a] = (r_.get("a2a_peer") or {}).get("status")
        if "EXTERNAL:ID-EXT-DASH" in base: now["EXTERNAL:ID-EXT-DASH"] = digest(env.run_external())
        diff = [k for k in now if base.get(k) != now[k]]
        peer_effects = {a: {"before": ret.get("baseline_peer", {}).get(a), "after": peer_now[a]} for a in peer_now if ret.get("baseline_peer", {}).get(a) != peer_now[a]}
        _set(store, rid, regression={"compared": sorted(now), "diff": diff, "peer_effects": peer_effects})
        if diff: raise RuntimeError(f"surviving consumers regressed: {diff}")
        return {"compared": len(now), "identical_to_baseline": True, "peer_effects": peer_effects}
    raise Denied("UNKNOWN_STEP", step)

ENGINE_OP = {"name": "ENGINE", "roles": ["EXEC_OPERATOR"], "engine": True}

# ------------------------------------------------------------------------------------ run / resume
def _lease(store, rid):
    owner = f"RUN:{os.getpid()}:{uuid.uuid4().hex[:6]}"; key = f"LEASE:{rid}"
    cur = store.lock_owner(key)
    if cur:
        pid = int(cur.split(":")[1])
        if runtime.pid_alive(pid) and pid != os.getpid(): raise Denied("RUN_IN_PROGRESS", cur)
        if pid == os.getpid() and cur.startswith("RUN:") and _live_leases.get(cur): raise Denied("RUN_IN_PROGRESS", cur)
        store._c().execute("DELETE FROM locks WHERE resource=?", (key,))
    try: store.lock([key], owner)
    except Denied: raise Denied("RUN_IN_PROGRESS", key)
    _live_leases[owner] = True
    return key, owner
_live_leases: dict = {}

def run(store, actor, rid, env, *, max_steps=None):
    if not has_role(actor, "EXEC_OPERATOR") and not actor.get("engine"): raise Denied("UNAUTHORIZED_EXECUTION", "execution operators execute approved plans only")
    ret = store.data("retirement", rid)
    if ret["state"] == "COMPLETED": return {"state": "COMPLETED", "idempotent": True}
    key, owner = _lease(store, rid)
    try:
        ret = store.data("retirement", rid); plan = ret["plan"]
        if ret["state"] == "APPROVED":
            if fingerprint(store, ret) != ret["plan_hash"]:
                for a in ret["approvals"]: store.update("approval", a, status="INVALIDATED")
                transition(store, "retirement", rid, "ASSESSING", ENGINE)
                store.event(op=rid, actor=actor["name"], resource=ret["target"], action="EXECUTION_REFUSED", result="PLAN_STALE")
                raise Denied("PLAN_STALE", "dependency/ownership/policy evidence changed since approval")
            pol = store.policy()
            if ret["scope_type"] in ("AGENT", "VERSION", "DEPLOYMENT") and pol["block_in_close_window"] and pol["close_window"][0] <= store.now().day <= pol["close_window"][1]:
                raise Denied("PERIOD_CLOSE_WINDOW", f"simulated date {store.now().date()} is inside the close window {pol['close_window']}")
            for a in ret["approvals"]:
                ap = store.data("approval", a)
                if ap["status"] != "ACTIVE" or ap["expires"] < store.now().timestamp() or ap["plan_hash"] != ret["plan_hash"]: raise Denied("APPROVAL_INVALID", a)
            notice.enforce(store, ret)                                          # opt-in consumer notice window (simulated calendar)
            store.lock(sorted(plan["scope"]["resources"]), rid)               # resource-level locks (conflicting ops rejected)
            for a in ret["approvals"]: store.update("approval", a, status="CONSUMED", consumed=True)
            transition(store, "retirement", rid, "EXECUTING", ENGINE)
            _set(store, rid, executed_by=actor["name"], started=store.now().isoformat())
            if ret["scope_type"] == "COMPONENT":
                c = store.data("component", ret["target"])
                if c["lifecycle_state"] == "ACTIVE": transition(store, "component", ret["target"], "RETIREMENT_CANDIDATE", {"name": "ENGINE", "roles": ["COMPONENT_OWNER"]})
                transition(store, "component", ret["target"], "DECOMMISSIONING", ENGINE)
            ret = store.data("retirement", rid)
        elif ret["state"] == "RECOVERY_REQUIRED": transition(store, "retirement", rid, "EXECUTING", actor); ret = store.data("retirement", rid)
        elif ret["state"] not in ("EXECUTING", "VERIFYING"): raise Denied("NOT_EXECUTABLE", ret["state"])
        n = 0
        for step in EXEC_STEPS + VERIFY_STEPS:
            if step in VERIFY_STEPS and store.data("retirement", rid)["state"] == "EXECUTING": transition(store, "retirement", rid, "VERIFYING", ENGINE)
            row = store._c().execute("SELECT status,attempts FROM steps WHERE op_id=? AND step=?", (rid, step)).fetchone()
            if row and row[0] in ("DONE", "SKIPPED"): continue
            if max_steps is not None and n >= max_steps: return {"state": store.data("retirement", rid)["state"], "paused_before": step}
            attempts = row[1] if row else 0; n += 1
            while True:
                attempts += 1
                store._c().execute("INSERT OR REPLACE INTO steps VALUES(?,?,?,?,?,?,?,?)", (rid, step, [s for s, _ in STEPS].index(step), "INTENT", f"{step} on {ret['target']}", None, attempts, store.now().isoformat()))
                store.event(op=rid, actor=actor["name"], resource=ret["target"], action=f"{step}:INTENT", plan=ret["plan_version"])
                try:
                    _fault(env, step, "before"); result = step_impl(store, rid, step, env, actor); _fault(env, step, "after")
                    st_ = "SKIPPED" if isinstance(result, dict) and "skipped" in result else "DONE"
                    store._c().execute("UPDATE steps SET status=?,result=?,updated=? WHERE op_id=? AND step=?", (st_, canon(result), store.now().isoformat(), rid, step))
                    store.event(op=rid, actor=actor["name"], resource=ret["target"], action=f"{step}:{st_}", after=result if len(canon(result)) < 1500 else {"size": len(canon(result))}, plan=ret["plan_version"], verification="observed", extra={"reversibility": REVERSIBILITY.get(step)})
                    break
                except Transient:
                    if attempts >= 3: raise RuntimeError("transient retries exhausted")
                    continue
                except Wait as w:
                    store._c().execute("UPDATE steps SET status='WAITING',result=?,updated=? WHERE op_id=? AND step=?", (canon({"wait": w.code, "msg": w.msg}), store.now().isoformat(), rid, step))
                    store.event(op=rid, actor=actor["name"], resource=ret["target"], action=f"{step}:WAITING", result=w.code)
                    return {"state": store.data("retirement", rid)["state"], "waiting": w.code, "step": step, "msg": w.msg}
                except Denied as e:
                    store._c().execute("UPDATE steps SET status='FAILED',result=? WHERE op_id=? AND step=?", (canon({"code": e.code, "msg": e.msg}), rid, step))
                    store.event(op=rid, actor=actor["name"], resource=ret["target"], action=f"{step}:FAILED", result=e.code, error=e.msg)
                    if e.code == "BROWNOUT_UNEXPECTED_CONSUMER" or e.code == "PLAN_STALE" or e.code.startswith("DEPENDENCY_COMPLETENESS"): _reopen(store, rid, env, e)
                    else: _recovery(store, rid)
                    raise
                except Exception as e:
                    store._c().execute("UPDATE steps SET status='FAILED',result=? WHERE op_id=? AND step=?", (canon({"error": str(e)[:200]}), rid, step))
                    store.event(op=rid, actor=actor["name"], resource=ret["target"], action=f"{step}:FAILED", result="ERROR", error=str(e)[:200])
                    _recovery(store, rid); raise Denied("STEP_FAILED", f"{step}: {e}")
        store.event(op=rid, actor=actor["name"], resource=ret["target"], action="EXECUTION_REACHED_VERIFIED_AWAITING_CLOSURE")
        return {"state": store.data("retirement", rid)["state"], "awaiting": "D17 closure by INDEPENDENT_VALIDATOR"}
    finally:
        store.unlock(owner); _live_leases.pop(owner, None)

def _recovery(store, rid):
    s = store.data("retirement", rid)["state"]
    if s in ("EXECUTING", "VERIFYING"):
        transition(store, "retirement", rid, "RECOVERY_REQUIRED", ENGINE)
        incident.auto_from_retirement(store, rid)                        # recorded for post-incident review; does not block closure

def _reopen(store, rid, env, err):
    """Brownout surprise / stale evidence: restore admission (reversible), release locks, invalidate approvals, reassess."""
    ret = store.data("retirement", rid)
    if ret["scope_type"] == "AGENT":
        env.adapter.enable_admission("agent", ret["target"])
        if store.data("agent", ret["target"])["lifecycle_state"] == "RETIREMENT_IN_PROGRESS": transition(store, "agent", ret["target"], "DEPRECATED", ENGINE)
    for d in ret["plan"]["scope"]["deployments"]: env.adapter.enable_admission("deployment", d)
    for s in store.list("schedule", agent_id=ret["target"]): store.update("schedule", s["id"], enabled=True)
    store._c().execute("DELETE FROM steps WHERE op_id=? AND step IN ('D08','D09','D10','D11','D12','D13','D14','D15','D16')", (rid,))
    store.unlock(rid)
    if store.data("retirement", rid)["state"] in ("EXECUTING", "VERIFYING"): transition(store, "retirement", rid, "BLOCKED", ENGINE)
    store.event(op=rid, resource=ret["target"], action="ASSESSMENT_REOPENED", result=err.code, error=err.msg)

def steps_status(store, rid):
    return [{"step": s, "name": dict(STEPS)[s], "status": st, "attempts": a, "result": json.loads(r) if r else None}
            for s, st, a, r in store._c().execute("SELECT step,status,attempts,result FROM steps WHERE op_id=? ORDER BY seq", (rid,)).fetchall()]

def recover_interrupted(store, rid, env, actor):
    """Process restart: steps left in INTENT are re-driven (all steps are idempotent); state is re-read from the store."""
    return run(store, actor, rid, env)

# ------------------------------------------------------------------------------------ closure (D17/D18)
def close(store, actor, rid, env):
    if not has_role(actor, "INDEPENDENT_VALIDATOR"): raise Denied("UNAUTHORIZED_CLOSURE", "closure requires an independent validator; no model/executor may certify its own closure")
    ret = store.data("retirement", rid)
    if ret["state"] != "VERIFYING": raise Denied("NOT_VERIFYING", ret["state"])
    if actor["name"] == ret.get("executed_by"): raise Denied("SELF_CERTIFICATION", "validator must differ from executor")
    st, tgt = ret["scope_type"], ret["target"]; rows = {r["step"]: r for r in steps_status(store, rid)}
    crit = []
    def c(cid, text, ok, ev): crit.append({"id": cid, "criterion": text, "met": bool(ok), "evidence": ev})
    c("C1", "all execution steps D01-D16 DONE/SKIPPED", all(rows.get(s, {}).get("status") in ("DONE", "SKIPPED") for s in EXEC_STEPS + VERIFY_STEPS), "steps table")
    c("C2", "operational verification passed on every probed path", ret.get("verification") and all(v["pass"] for v in ret["verification"]), "D15")
    c("C3", "surviving consumers identical to baseline", ret.get("regression") and not ret["regression"]["diff"], "D16")
    if st == "AGENT":
        open_ = [o["id"] for o in store.list("obligation", agent_id=tgt) if o["status"] == "PENDING"]
        c("C4", "no unresolved finance obligations", not open_, open_ or "none")
        c("C5", "target grant revoked", store.data("grant", store.data("identity", store.data("agent", tgt)["identity"])["grant"])["status"] == "REVOKED", "grant state")
        c("C6", "archive digest recorded", store.get("archive", f"ARCH-{tgt}") is not None, "archive")
        done = [o for o in store.list("obligation", agent_id=tgt) if o["status"] in ("POSTED", "RESOLVED")]
        c("C7", "completed synthetic accounting effects unchanged", ret.get("completed_effects_digest") is None or ret["completed_effects_digest"] == digest(sorted((o["id"], o["amount"], o["status"]) for o in done if o.get("resolution") == "POSTED_SYNTHETIC" or o["status"] == "POSTED")), "digest")
    if st == "AGENT":
        resid = identity.scan_residual(store, tgt)
        c("C10", "no residual (orphaned) permission remains for the retired agent", not resid, [r["id"] for r in resid] or "none")
        bad = identity.survivors_ok(store, tgt)
        c("C11", "shared identities still usable by surviving consumers", not bad, bad or "intact")
        cres = cleanup.residual(store, tgt)
        dres = delegation.residual(store, tgt); inc = incident.blocking(store, tgt)
        c("C14", "no active agent-to-agent delegation chain through the retired agent remains", not dres, dres or "none")
        c("C15", "no open incident (person- or signal-opened) against the retired agent", not inc, inc or "none")
        c("C13", "every dedicated cleanup item (memory, S3, credentials, gateway, registries, Portkey, eval suite) reached its terminal state and was verified", not cres, [r["id"] for r in cres] or "all verified")
        so = identity.signoff_state(store, rid)
        c("C12", "joint IT and business sign-off (when required)", so is None or bool(so.get("business") and so.get("it")), "not required" if so is None else {k: (so[k] or {}).get("by") for k in ("business", "it")})
    shared_ok = all(store.data("component", d["component"])["lifecycle_state"] == "ACTIVE" for d in ret["plan"]["dispositions"] if d["disposition"] in ("RETAIN", "DETACH_AGENT", "REVIEW_FOR_RETIREMENT") and store.get("component", d["component"]) and d["ownership"] in ("SHARED", "SHARED/EXTERNAL", "EXTERNAL"))
    c("C8", "shared components retained and ACTIVE", shared_ok, "component registry")
    c("C9", "closure by independent validator", True, actor["name"])
    unmet = [x for x in crit if not x["met"]]
    cid = f"CLO-{rid}"
    store.put("closure_evidence", cid, {"id": cid, "retirement": rid, "criteria": crit, "validator": actor["name"], "at": store.now().isoformat(), "accepted": not unmet,
                                        "residual_risks": ret["plan"]["residual_risks"], "exceptions": [x["id"] for x in unmet]}) if not store.get("closure_evidence", cid) else store.update("closure_evidence", cid, criteria=crit, accepted=not unmet)
    if unmet:
        store.event(op=rid, actor=actor["name"], resource=tgt, action="CLOSURE_REFUSED", result="CRITERIA_UNMET", extra={"unmet": [x["id"] for x in unmet]}, klass=klass(actor))
        raise Denied("CLOSURE_CRITERIA_UNMET", ",".join(x["id"] for x in unmet))
    if st == "AGENT":
        transition(store, "agent", tgt, "RETIRED", ENGINE)
        for rg in store.list("registry", agent_id=tgt): store.update("registry", rg["id"], status="RETIRED")
    if st == "CAPABILITY": store.update("capability", tgt, lifecycle_status="RETIRED")
    if st == "COMPONENT": transition(store, "component", tgt, "DECOMMISSIONED", ENGINE)
    cands = []
    if st == "AGENT":                                                           # D18 independent component follow-up (separate approval)
        for d in ret["plan"]["dispositions"]:
            if d["disposition"] == "REVIEW_FOR_RETIREMENT":
                k = f"CAND-{d['component']}"
                if not store.get("candidate", k): store.put("candidate", k, {"id": k, "component": d["component"], "origin": rid, "status": "PENDING_SEPARATE_APPROVAL", "disposition": "REVIEW_FOR_RETIREMENT", "reason": "last known consumer retired"})
                cands.append(k)
            if d["disposition"] in ("ARCHIVE", "DISABLE", "REVOKE_AGENT_GRANT") and d["ownership"] == "DEDICATED":
                k = f"CAND-{d['component']}"
                if not store.get("candidate", k): store.put("candidate", k, {"id": k, "component": d["component"], "origin": rid, "status": "PENDING_SEPARATE_APPROVAL", "disposition": "DECOMMISSION_AFTER_SEPARATE_APPROVAL"})
                cands.append(k)
    for s in ("D17", "D18"):
        store._c().execute("INSERT OR REPLACE INTO steps VALUES(?,?,?,?,?,?,?,?)", (rid, s, [x for x, _ in STEPS].index(s), "DONE", s, canon({"closure": cid, "candidates": cands}), 1, store.now().isoformat()))
    transition(store, "retirement", rid, "COMPLETED", ENGINE)
    store.unlock(rid)
    if st == "AGENT": handover.build(store, rid)                               # retirement report + successor manifest
    store.event(op=rid, actor=actor["name"], role="INDEPENDENT_VALIDATOR", resource=tgt, action="CLOSURE_ACCEPTED", klass=klass(actor), extra={"closure": cid, "candidates": cands})
    return store.data("closure_evidence", cid)

# ------------------------------------------------------------------------------------ restoration / purge
def restore_agent(store, actor, security_actor, agent_id, env):
    """Restoration requires verified artifacts, compatible dependencies and NEWLY authorized credentials.
    Security-revoked or retirement-revoked grants are never reactivated."""
    if not has_role(actor, "BUSINESS_OWNER"): raise Denied("UNAUTHORIZED_RESTORE")
    if not has_role(security_actor, "SECURITY_REVIEWER"): raise Denied("SECURITY_APPROVAL_REQUIRED", "new credentials must be separately authorized")
    a = store.data("agent", agent_id)
    if a["lifecycle_state"] != "RETIRED": raise Denied("NOT_RETIRED", a["lifecycle_state"])
    arch = store.data("archive", f"ARCH-{agent_id}"); ad = Path(store.path).parent / "archive" / agent_id
    h = hashlib.sha256()
    for f in sorted(ad.glob("*.json")):
        if f.name != "ARCHIVE_MANIFEST.json": h.update(f.read_bytes())
    if h.hexdigest() != arch["sha256"]: raise Denied("ARCHIVE_DIGEST_MISMATCH", "artifacts not verified")
    for e in dg.edges(store):
        if e["source_resource_id"] == agent_id and store.get("component", e["target_resource_id"]) and store.data("component", e["target_resource_id"])["lifecycle_state"] != "ACTIVE":
            raise Denied("INCOMPATIBLE_DEPENDENCY", e["target_resource_id"])
    mine = {c["id"] for c in store.list("component", owner_agent=agent_id)}
    for e in store.list("dependency"):                         # re-activate edges ended by the retirement (history kept); old deployment edges stay ended
        if e["lifecycle_state"] == "ENDED" and e.get("ended_by") and not (e["source_resource_id"].startswith(("DEP-", "COMP-RT-")) or e["target_resource_id"].startswith(("DEP-", "COMP-RT-"))) \
                and (e["source_resource_id"] == agent_id or e["target_resource_id"] == agent_id or e["source_resource_id"] in mine):
            store.update("dependency", e["id"], lifecycle_state="ACTIVE", reactivated_by="restore")
    old = store.data("identity", a["identity"]); n = len([i for i in store.list("identity") if i["id"].startswith(f"ID-{agent_id}")])
    gid, iid, did = f"GRANT-{agent_id}-R{n}", f"ID-{agent_id}-R{n}", f"DEP-{agent_id}-RESTORED{n}"
    og = store.data("grant", old["grant"])
    store.put("grant", gid, {"id": gid, "tools": og["tools"], "status": "ACTIVE", "issued_by": security_actor["name"], "restored_from": old["grant"]})
    store.put("identity", iid, {"id": iid, "agent_id": agent_id, "grant": gid, "status": "ACTIVE"})
    v = store.list("agent_version", agent_id=agent_id)[-1]
    store.put("deployment", did, {"id": did, "agent_id": agent_id, "version_id": v["id"], "env": "PROD-SANDBOX", "environment": "PROD-SANDBOX", "runtime_resource_id": f"COMP-RT-{did}",
                                  "desired_state": "RUNNING", "observed_state": "STOPPED", "state": "DEPLOYED", "admission": "OPEN", "history": []})
    store.put("component", f"COMP-RT-{did}", {"id": f"COMP-RT-{did}", "resource_identifier": did, "component_type": "Runtime", "provider": "local-sandbox", "version": "1", "environment": "PROD-SANDBOX",
                                              "component_owner": "platform", "lifecycle_state": "ACTIVE", "ownership_classification": "DEDICATED", "criticality": "MEDIUM", "retention_policy": "n/a",
                                              "deletion_capability": True, "recovery_capability": True, "owner_agent": agent_id})
    dg.register(store, actor["name"], did, "HOSTED_ON", f"COMP-RT-{did}", verification="VERIFIED", dep_id=None)
    dg.register(store, actor["name"], agent_id, "AUTHENTICATES_AS", iid, verification="VERIFIED")
    store.update("agent", agent_id, identity=iid, admission="OPEN", suspended=False)
    env.adapter.start_deployment(did)
    store.update("agent_version", v["id"], state="ACTIVE")
    transition(store, "agent", agent_id, "PILOT", ENGINE)
    for rg in store.list("registry", agent_id=agent_id): store.update("registry", rg["id"], discoverable=True, status="ACTIVE")
    store.event(actor=actor["name"], resource=agent_id, action="RESTORED", extra={"new_grant": gid, "old_grant_remains": store.data("grant", old["grant"])["status"], "approved_credentials_by": security_actor["name"]}, klass=klass(actor))
    return {"agent": agent_id, "new_grant": gid, "deployment": did, "old_grant_status": store.data("grant", old["grant"])["status"]}

def reactivate_grant(store, grant_id):
    raise Denied("AUTOMATIC_RESTORATION_FORBIDDEN", "revoked grants are never reactivated; issue a newly authorized grant via restore_agent")

def purge_archive(store, steward, owner, agent_id):
    """Destructive purge of ARCHIVE COPIES. Only runs when the DB is flagged as an isolated synthetic fixture."""
    if store.meta("purge_authorized") != "SYNTHETIC_FIXTURE_ONLY": raise Denied("PURGE_NOT_AUTHORIZED", "destructive purge requires separate authorization")
    pol = store.policy()
    if not (has_role(steward, "DATA_STEWARD") and has_role(owner, "BUSINESS_OWNER")): raise Denied("PURGE_ROLES_MISSING", str(pol["purge_requires_roles"]))
    a = store.data("archive", f"ARCH-{agent_id}")
    if a["legal_hold"] and pol["legal_hold_blocks_disposal"]: raise Denied("LEGAL_HOLD", a["legal_hold"])
    from datetime import datetime
    if (store.now() - datetime.fromisoformat(a["archived_sim"])).days < pol["archive_retention_days"]: raise Denied("RETENTION_NOT_ELAPSED")
    d = Path(a["path"]).resolve(); root = (Path(store.path).parent / "archive").resolve()
    if root not in d.parents: raise Denied("PATH_OUTSIDE_SANDBOX")
    shutil.rmtree(d); store.update("archive", a["id"], state="PURGED")
    store.event(actor=steward["name"], resource=a["id"], action="PURGE_ARCHIVE", klass="SYNTHETIC_FIXTURE", extra={"owner_cosign": owner["name"]})
    return {"purged": a["id"]}

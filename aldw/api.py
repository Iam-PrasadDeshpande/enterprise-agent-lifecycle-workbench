"""Control-plane API (FastAPI). All lifecycle/retirement mutations happen here, server-side, with role checks.
Auth: X-ALDW-Key header -> persona (demo identities; NOT an enterprise IdP). The Streamlit UI never touches the DB."""
import json, os, re, secrets, time
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel
from . import retire as R, depgraph as dg, lifecycle as L, runtime, evidence, scenarios, finance, onboard, advisor
from . import estate as estate_mod
from . import consistency, identity as ID, ops as OPS, signals as SG, cleanup as CL, notice as NT, delegation as DG, incident as IN, handover as HO
from .domain import Denied, SMS, ROLES
from .enforce import issue_token
from .seed import PERSONAS, seed
from .store import Store
from .runtime import LocalSandboxAdapter, CAPABILITY_MATRIX, EXTERNAL_ADAPTERS


class Platform:
    def __init__(self, db_path, mode="INPROC", mcp_url=None):
        self.db = str(db_path)
        fresh = not Path(self.db).exists()
        self.store = seed(self.db, mode=mode, mcp_url=mcp_url, start=fresh and True) if fresh else Store(self.db)
        self.mode, self.mcp_url = mode, mcp_url
        self.adapter = LocalSandboxAdapter(self.store, mode, mcp_url)
        self.env = R.Env(self.store, self.adapter, mcp_url)
        kf = Path(self.db + ".users.json")
        if not kf.exists():
            kf.write_text(json.dumps({k: secrets.token_urlsafe(18) for k in PERSONAS}))
        self.keys = {v: k for k, v in json.loads(kf.read_text()).items()}
        self.keyfile = kf


def create_app(db_path, mode="INPROC", mcp_url=None) -> FastAPI:
    P = Platform(db_path, mode, mcp_url)
    app = FastAPI(title="ALDW Control Plane", version="0.3.0")
    app.state.platform = P

    def me(x_aldw_key: str = Header(default="")):
        u = P.keys.get(x_aldw_key)
        if not u:
            raise HTTPException(401, "UNAUTHENTICATED")
        return {"name": u, "roles": PERSONAS[u]["roles"], "demo": True}

    @app.exception_handler(Denied)
    async def _denied(_, e: Denied):
        return __import__("fastapi").responses.JSONResponse({"code": e.code, "msg": e.msg}, status_code=409 if e.code in ("VERSION_CONFLICT", "RESOURCE_LOCKED", "RUN_IN_PROGRESS") else 403 if "UNAUTHORIZED" in e.code or e.code in ("TOKEN_INVALID", "TOKEN_REVOKED") else 422)

    S = P.store

    # ---------------------------------------------------------------- read
    @app.get("/health")
    def health():
        return {"ok": True, "mode": P.mode, "mcp": P.mcp_url, "sim_time": S.now().isoformat()}

    @app.get("/whoami")
    def whoami(u=Depends(me)): return u

    @app.get("/summary")
    def summary(u=Depends(me)):
        ag = S.list("agent"); comps = S.list("component")
        return {"sim_time": S.now().isoformat(), "mode": P.mode, "mcp_url": P.mcp_url,
                "agents": [{k: a[k] for k in ("id", "agent_name", "lifecycle_state", "suspended", "admission", "risk_classification", "capability")} for a in ag],
                "lifecycle_distribution": {s: sum(1 for a in ag if a["lifecycle_state"] == s) for s in sorted({a["lifecycle_state"] for a in ag})},
                "components": len(comps), "shared": sum(1 for c in comps if c["ownership_classification"] in ("SHARED", "EXTERNAL")),
                "blocked_retirements": [r["id"] for r in S.list("retirement") if r["state"] == "BLOCKED"],
                "awaiting_approval": [r["id"] for r in S.list("retirement") if r["state"] == "AWAITING_APPROVAL"],
                "pending_obligations": [o["id"] for o in S.list("obligation") if o["status"] == "PENDING"],
                "dependency_completeness": dg.completeness(S, {c["id"] for c in comps})[0],
                "evidence_events": len(S.events()), "chain": evidence.verify_chain(S)["ok"],
                "evidence_classes": {k: sum(1 for e in S.events() if e["classification"] == k) for k in sorted({e["classification"] for e in S.events()})}}

    def _list(kind):
        def f(u=Depends(me)): return S.list(kind)
        return f
    for k, path in [("agent", "/agents"), ("agent_version", "/versions"), ("deployment", "/deployments"), ("component", "/components"), ("dependency", "/dependencies"),
                    ("capability", "/capabilities"), ("grant", "/grants"), ("identity", "/identities"), ("obligation", "/obligations"), ("consumer", "/consumers"),
                    ("retirement", "/retirements"), ("registry", "/registry"), ("candidate", "/candidates"), ("closure_evidence", "/closures"), ("approval", "/approvals")]:
        app.get(path)(_list(k))

    @app.get("/estate")
    def estate(u=Depends(me)):
        """Cockpit estate view: every agent with technology, platforms, state and a footprint summary."""
        out = []
        for a in S.list("agent"):
            fp = estate_mod.footprint(S, a["id"])
            out.append({"id": a["id"], "name": a["agent_name"], "technology": a["technology"], "technology_label": fp["technology_label"], "platforms": a["platforms"],
                        "host_platform": a["host_platform"], "state": a["lifecycle_state"], "suspended": a["suspended"], "risk": a["risk_classification"],
                        "capability": a["capability"], "peer": a.get("peer"), "dedicated": len(fp["dedicated"]), "shared": len(fp["shared"]),
                        "inbound": len(fp["inbound_consumers"]), "last_consumer_of": [s["id"] for s in fp["shared"] if not s["other_consumers"]],
                        "deployments": fp["deployments"], "workload": a["workload"]})
        return {"agents": out, "platforms": [{"id": k, **{x: v for x, v in P.items() if x != "data"}, "data": P["data"],
                                              "agents": [a["id"] for a in S.list("agent") if k in a["platforms"] and a["lifecycle_state"] != "RETIRED"],
                                              "credential_state": S.data("component", P["cred"])["operational"]} for k, P in estate_mod.PLATFORMS.items()],
                "technologies": estate_mod.TECH_LABEL}

    class Ask(BaseModel):
        question: str

    @app.post("/advisor/ask")
    def advisor_ask(b: Ask, u=Depends(me)): return advisor.ask(S, b.question)

    @app.get("/advisor/tools")
    def advisor_tools(u=Depends(me)): return advisor.TOOL_SPEC

    @app.get("/agents/{aid}/footprint")
    def footprint(aid: str, u=Depends(me)): return estate_mod.footprint(S, aid)

    @app.get("/impact/{scope}/{target}")
    def impact_preview(scope: str, target: str, u=Depends(me)):
        """Read-only what-if: builds the plan WITHOUT creating a retirement or changing anything."""
        return R.build_plan(S, scope.upper(), target)

    class Reg(BaseModel):
        name: str
        technology: str
        purpose: str = ""
        risk: str = "MEDIUM"
        peer: str | None = None

    @app.post("/agents/register")
    def register(b: Reg, u=Depends(me)):
        aid = onboard.register_agent(S, u, b.name, b.technology, b.purpose, b.risk, b.peer)
        return {"id": aid, "state": S.data("agent", aid)["lifecycle_state"]}

    @app.post("/agents/{aid}/deploy")
    def deploy(aid: str, u=Depends(me)): return {"deployment": onboard.deploy_agent(S, u, P.adapter, aid)}

    @app.get("/graph/analysis")
    def analysis(u=Depends(me)):
        return {"cycles": dg.cycles(S), "sccs": dg.sccs(S), "shared": dg.shared_analysis(S), "orphans": dg.orphans(S), "env_violations": dg.env_violations(S),
                "completeness_all": dg.completeness(S, {c["id"] for c in S.list("component")}), "locks": S.locks()}

    @app.get("/graph/impact/{res}")
    def impact(res: str, u=Depends(me)):
        return {"resource": res, "forward": dg.forward(S, res), "reverse": dg.reverse(S, res), "direct_consumers": dg.direct_consumers(S, res)}

    @app.get("/graph/completeness/{res}")
    def comp_(res: str, u=Depends(me)):
        sc = R.scope_of(S, "AGENT", res)["resources"] if S.get("agent", res) else {res}
        st, why = dg.completeness(S, sc); return {"state": st, "reasons": why, "scope": sorted(sc)}

    @app.get("/state-machines")
    def sms(u=Depends(me)):
        return {k: [{"from": a, "to": b, "roles": sorted(r["roles"]) or ["(governed workflow only)"], "gates": list(r["gates"]), "reversible": r["reversible"]} for (a, b), r in v.items()] for k, v in SMS.items()}

    @app.get("/retirements/{rid}")
    def ret(rid: str, u=Depends(me)):
        return {"retirement": S.data("retirement", rid), "steps": R.steps_status(S, rid), "approvals": [S.data("approval", a) for a in S.data("retirement", rid)["approvals"]]}

    @app.get("/events")
    def events(limit: int = 200, op: str | None = None, u=Depends(me)):
        ev = S.events(operation_id=op) if op else S.events()
        return ev[-limit:]

    @app.get("/consistency")
    def consistency_(u=Depends(me)): return consistency.detect(S, P.adapter)

    @app.get("/observations")
    def obs(limit: int = 200, u=Depends(me)): return S.observations()[-limit:]

    @app.get("/evidence/verify")
    def ev_verify(u=Depends(me)): return evidence.verify_chain(S)

    @app.post("/evidence/export")
    def ev_export(u=Depends(me)):
        out = Path(P.db).parent / "exports" / time.strftime("%Y%m%d-%H%M%S")
        m = evidence.export(S, str(out)); return {"dir": str(out), **m}

    @app.get("/adapter/capabilities")
    def caps(u=Depends(me)): return {"local_sandbox": CAPABILITY_MATRIX, "external": EXTERNAL_ADAPTERS}

    @app.get("/policy")
    def pol(u=Depends(me)): return S.policy()

    @app.get("/workers")
    def workers(u=Depends(me)):
        return [{"deployment": d["id"], "agent": d["agent_id"], "desired": d["desired_state"], "observed": d["observed_state"], "state": d["state"], "pid": d.get("pid"),
                 "port": d.get("port"), "runtime_mode": d.get("runtime_mode"), "admission": d.get("admission"),
                 "verify": P.adapter.verify_state(d["id"]), "heartbeat_age_s": round(time.time() - d["heartbeat"], 1) if d.get("heartbeat") else None} for d in S.list("deployment")]

    # ---------------------------------------------------------------- lifecycle
    class Trans(BaseModel):
        to: str
        reason: str = ""

    @app.post("/agents/{aid}/transition")
    def trans(aid: str, b: Trans, u=Depends(me)): return L.transition(S, "agent", aid, b.to, u, reason=b.reason)

    class Gate(BaseModel):
        gate: str
        passed: bool = True

    @app.post("/agents/{aid}/gate")
    def gate(aid: str, b: Gate, u=Depends(me)): L.record_gate(S, aid, b.gate, u, passed=b.passed); return S.data("agent", aid)["gates"]

    class Reason(BaseModel):
        reason: str = ""

    @app.post("/agents/{aid}/suspend")
    def susp(aid: str, b: Reason, u=Depends(me)): L.suspend(S, aid, u, b.reason); return {"suspended": True}

    @app.post("/agents/{aid}/resume")
    def res_(aid: str, u=Depends(me)): L.resume(S, aid, u); return {"suspended": False}

    # ---------------------------------------------------------------- execution (gateway)
    class Invoke(BaseModel):
        agent_id: str
        mode: str = "DETERMINISTIC"

    @app.post("/gateway/invoke")
    def gw(b: Invoke, authorization: str = Header(default="")):
        """Gateway: caller presents a delegated bearer token (not a persona key). Lifecycle admission enforced here AND at worker/MCP."""
        return R.gateway_invoke(S, authorization.replace("Bearer ", ""), b.agent_id, b.mode, P.mcp_url)

    @app.post("/demo/invoker-token")
    def inv_tok(u=Depends(me)):
        if "EXEC_OPERATOR" not in u["roles"]:
            raise Denied("UNAUTHORIZED_EXECUTION", "only execution operators may obtain the ops invoker token")
        return {"token": issue_token(S, "ID-OPS"), "note": "demo delegated token for ID-OPS"}

    @app.post("/execute/{aid}")
    def execute(aid: str, b: Invoke, u=Depends(me)):
        """Operator-initiated run via the gateway path using the ops delegated identity."""
        if "EXEC_OPERATOR" not in u["roles"]:
            raise Denied("UNAUTHORIZED_EXECUTION", "execution operators only")
        r = R.gateway_invoke(S, issue_token(S, "ID-OPS"), aid, b.mode, P.mcp_url)
        return r

    class WK(BaseModel):
        action: str

    @app.post("/workers/{dep}")
    def worker(dep: str, b: WK, u=Depends(me)):
        if "EXEC_OPERATOR" not in u["roles"]:
            raise Denied("UNAUTHORIZED_EXECUTION")
        d = S.data("deployment", dep)
        if b.action == "start":
            if S.data("agent", d["agent_id"])["lifecycle_state"] not in ("PILOT", "PRODUCTION", "DEPRECATED"):
                raise Denied("AGENT_NOT_ADMITTING", "cannot start workers for non-admitting agent")
            S.update("deployment", dep, desired_state="RUNNING"); P.adapter.start_deployment(dep)
        elif b.action == "stop":
            P.adapter.stop_deployment(dep)
        return P.adapter.verify_state(dep)

    # ---------------------------------------------------------------- retirement
    class RetReq(BaseModel):
        scope_type: str
        target: str
        reason: str
        replacement: str | None = None

    @app.post("/retirements")
    def ret_new(b: RetReq, u=Depends(me)): return {"id": R.request(S, u, b.scope_type, b.target, b.reason, b.replacement)}

    @app.post("/retirements/{rid}/assess")
    def ret_assess(rid: str, u=Depends(me)): return R.assess(S, u, rid)

    @app.post("/retirements/{rid}/dry-run")
    def ret_dry(rid: str, u=Depends(me)): return R.dry_run(S, rid)

    @app.post("/retirements/{rid}/approve")
    def ret_appr(rid: str, u=Depends(me)): return R.approve(S, u, rid)

    class Sub(BaseModel):
        approval_id: str

    @app.post("/retirements/{rid}/submit-approval")
    def ret_sub(rid: str, b: Sub, u=Depends(me)): return R.submit_approval(S, rid, b.approval_id)

    class Run(BaseModel):
        max_steps: int | None = None

    @app.post("/retirements/{rid}/run")
    def ret_run(rid: str, b: Run, u=Depends(me)): return R.run(S, u, rid, P.env, max_steps=b.max_steps)

    @app.post("/retirements/{rid}/close")
    def ret_close(rid: str, u=Depends(me)): return R.close(S, u, rid, P.env)

    @app.post("/retirements/{rid}/cancel")
    def ret_cancel(rid: str, u=Depends(me)):
        from .lifecycle import transition
        transition(S, "retirement", rid, "CANCELLED", u); S.unlock(rid); return {"state": "CANCELLED"}

    class Obl(BaseModel):
        resolution: str

    @app.post("/obligations/{oid}/resolve")
    def obl(oid: str, b: Obl, u=Depends(me)): R.resolve_obligation(S, u, oid, b.resolution); return S.data("obligation", oid)

    class Ack(BaseModel):
        source: str
        target: str
        arrangement: str

    @app.post("/consumers/ack")
    def ack(b: Ack, u=Depends(me)): R.ack_consumer(S, u, b.source, b.target, b.arrangement); return {"ok": True}

    class Clock(BaseModel):
        days: float

    @app.post("/clock/advance")
    def clock(b: Clock, u=Depends(me)):
        if not set(u["roles"]) & {"EXEC_OPERATOR", "BUSINESS_OWNER"}:
            raise Denied("UNAUTHORIZED_CLOCK", "simulated clock control")
        return {"sim_time": S.advance_days(b.days).isoformat(), "note": "SIMULATED business calendar"}

    class Rest(BaseModel):
        agent_id: str

    @app.post("/restore")
    def restore(b: Rest, u=Depends(me)):
        sec = {"name": "sec.reviewer", "roles": PERSONAS["sec.reviewer"]["roles"], "demo": True}
        return R.restore_agent(S, u, sec if "SECURITY_REVIEWER" not in u["roles"] else u, b.agent_id, P.env)

    # ---------------------------------------------------------------- scenario lab (isolated sandboxes per session)
    runs: dict = {}

    @app.get("/scenarios")
    def sc_list(u=Depends(me)): return scenarios.CATALOG

    class ScRun(BaseModel):
        name: str
        session: str

    @app.post("/scenarios/run")
    def sc_run(b: ScRun, u=Depends(me)):
        sid = re.sub(r"[^A-Za-z0-9_-]", "", b.session)[:40] or "anon"
        runs[sid] = runs.get(sid, 0) + 1
        if runs[sid] > 25:
            raise HTTPException(429, "scenario run limit per session reached")
        return scenarios.run_scenario(b.name, Path(P.db).parent / "sessions" / sid)


    # ---------------------------------------------------------------- identity & entitlement lifecycle (synthetic SAP + Microsoft Entra ledger)
    @app.get("/identity/ledger/{agent}")
    def id_ledger(agent: str, u=Depends(me)): return {"agent": agent, "view": ID.view(S, agent), "preview": ID.preview(S, agent), "residual": ID.scan_residual(S, agent) if S.data("agent", agent)["lifecycle_state"] in ("RETIREMENT_IN_PROGRESS", "RETIRED") else [],
                                                    "execution": ID.EXECUTION, "note": "synthetic ledger; no SAP system or Microsoft tenant is contacted"}

    @app.get("/identity/owners")
    def id_owners(u=Depends(me)): return ID.owners(S)

    class OwnerEv(BaseModel):
        person: str
        event: str

    @app.post("/identity/owner-event")
    def id_owner_ev(b: OwnerEv, u=Depends(me)): return ID.owner_event(S, u, b.person, b.event)

    class Reassign(BaseModel):
        agent: str
        new_owner: str

    @app.post("/identity/reassign")
    def id_reassign(b: Reassign, u=Depends(me)): return ID.reassign_owner(S, u, b.agent, b.new_owner)

    class Recert(BaseModel):
        agent: str
        decisions: dict

    @app.post("/identity/recertify")
    def id_recert(b: Recert, u=Depends(me)): return ID.recertify(S, u, b.agent, b.decisions)

    class Agent1(BaseModel):
        agent: str

    @app.post("/identity/simulate-residual")
    def id_resid(b: Agent1, u=Depends(me)): return ID.inject_residual(S, u, b.agent)

    class Orph(BaseModel):
        entitlement: str
        resolution: str = "REVOKE"

    @app.post("/identity/resolve-orphan")
    def id_orphan(b: Orph, u=Depends(me)): return ID.resolve_orphan(S, u, b.entitlement, b.resolution)

    @app.get("/identity/signoff/{rid}")
    def id_so(rid: str, u=Depends(me)): return ID.signoff_state(S, rid)

    @app.post("/identity/signoff/{rid}/require")
    def id_so_req(rid: str, u=Depends(me)): return ID.require_signoff(S, u, rid)

    class Side(BaseModel):
        side: str

    @app.post("/identity/signoff/{rid}")
    def id_so_sign(rid: str, b: Side, u=Depends(me)): return ID.sign(S, u, rid, b.side)

    @app.post("/identity/attempt/{ent}")
    def id_attempt(ent: str, u=Depends(me)):
        try:
            return {"result": "ACCEPTED", **ID.attempt_access(S, ent)}
        except Denied as e:
            return {"result": "REJECTED", "code": e.code, "msg": e.msg, "execution": ID.EXECUTION}

    # ---------------------------------------------------------------- operations & economics (SYNTHETIC_FIXTURE telemetry; signals are recommendations only)
    @app.get("/ops/portfolio")
    def ops_portfolio(u=Depends(me)): return OPS.portfolio(S)

    @app.get("/ops/agent/{agent}")
    def ops_agent(agent: str, u=Depends(me)):
        S.data("agent", agent); return OPS.agent_view(S, agent)

    @app.get("/ops/signals")
    def ops_signals(u=Depends(me)): return {"signals": SG.evaluate(S), "config_version": SG.config_version(S), "thresholds": SG.config(S), "note": SG.NOTE}

    @app.post("/ops/evaluate")
    def ops_evaluate(u=Depends(me)):
        sigs = SG.evaluate(S); return {"signals": len(sigs), "config_version": SG.config_version(S)}

    @app.get("/ops/config")
    def ops_config_get(u=Depends(me)):
        from . import ops_config as C
        return {"version": SG.config_version(S), "thresholds": SG.config(S), "defaults": C.DEFAULTS, "descriptions": {k: v[4] for k, v in C.THRESHOLDS.items()}, "history": S.data("ops_config", "active")["history"],
                "platform_min_sdk": C.PLATFORM_MIN_SDK, "catalogue": C.MODEL_CATALOGUE, "designed": C.DESIGNED, "evidence_class": C.EVIDENCE_CLASS}

    class Thr(BaseModel):
        key: str
        value: float

    @app.post("/ops/config")
    def ops_config_set(b: Thr, u=Depends(me)): return SG.set_threshold(S, u, b.key, b.value)

    @app.get("/cleanup/{agent}")
    def cleanup_view(agent: str, u=Depends(me)):
        S.data("agent", agent); return {"agent": agent, "items": CL.view(S, agent), "preview": CL.preview(S, agent), "execution": CL.EXECUTION,
                                        "note": "simulated cleanup in the local ledger; no AWS / S3 / Portkey / gateway system is contacted"}

    # ---------------------------------------------------------------- retirement practices: notice, delegation chains, incidents, report
    @app.get("/notice/{agent}/usage")
    def nt_usage(agent: str, u=Depends(me)):
        S.data("agent", agent); return NT.usage_report(S, agent)

    @app.get("/retirements/{rid}/notice")
    def nt_state(rid: str, u=Depends(me)): return NT.state(S, rid)

    class NoticeIn(BaseModel):
        days: int | None = None

    @app.post("/retirements/{rid}/notice")
    def nt_issue(rid: str, b: NoticeIn, u=Depends(me)): return NT.issue(S, u, rid, b.days)

    class Reason(BaseModel):
        reason: str

    @app.post("/retirements/{rid}/notice/waive")
    def nt_waive(rid: str, b: Reason, u=Depends(me)): return NT.waive(S, u, rid, b.reason)

    @app.get("/chains/{agent}")
    def chains(agent: str, u=Depends(me)):
        S.data("agent", agent); return DG.audit(S, agent)

    class IncIn(BaseModel):
        agent: str
        title: str = ""
        severity: str = "MEDIUM"
        from_signal: bool = False

    @app.get("/incidents")
    def inc_list(u=Depends(me)): return S.list("incident")

    @app.post("/incidents")
    def inc_open(b: IncIn, u=Depends(me)): return IN.from_signal(S, u, b.agent) if b.from_signal else IN.open_incident(S, u, b.agent, b.title, b.severity)

    class Review(BaseModel):
        review: str

    @app.post("/incidents/{iid}/resolve")
    def inc_resolve(iid: str, b: Review, u=Depends(me)): return IN.resolve(S, u, iid, b.review)

    @app.get("/retirements/{rid}/report")
    def ret_report(rid: str, u=Depends(me)): return HO.get(S, rid)

    class Lesson(BaseModel):
        text: str

    @app.post("/retirements/{rid}/report/lesson")
    def ret_lesson(rid: str, b: Lesson, u=Depends(me)): return HO.add_lesson(S, u, rid, b.text)

    @app.get("/finance/tools")
    def ft(u=Depends(me)): return finance.TOOL_NAMES
    return app


def app_factory():
    db = os.environ.get("ALDW_DB", "artifacts/aldw.db")
    Path(db).parent.mkdir(parents=True, exist_ok=True)
    return create_app(db, os.environ.get("ALDW_MODE", "INPROC"), os.environ.get("ALDW_MCP_URL") or None)

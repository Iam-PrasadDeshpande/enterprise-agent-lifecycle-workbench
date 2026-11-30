"""Workload execution, tool transports (real MCP / in-process), provider-neutral model interface,
and the local sandbox adapter (real worker processes or in-process simulation)."""
from __future__ import annotations
import asyncio, json, os, signal, socket, subprocess, sys, time, urllib.request, uuid
from pathlib import Path
from . import finance
from .domain import Denied
from .enforce import authorize, authorize_identity, admit_agent_invocation, issue_token
from .store import Store

# ------------------------------------------------------------------ model interface (provider-neutral)
class ModelProvider:
    name, mode = "abstract", "NONE"
    def next_calls(self, agent_id, allowed_tools, history): raise NotImplementedError

class FixtureModel(ModelProvider):
    """EXPLICITLY LABELLED TEST FIXTURE - scripted responses, NOT live inference.
    vulnerable=True emulates a model that obeys instructions embedded in data (prompt-injection test)."""
    name, mode = "fixture-model/1", "FIXTURE_MODEL"
    def __init__(self, vulnerable=False): self.vulnerable = vulnerable
    def next_calls(self, agent_id, allowed_tools, history):
        if not history:
            return [{"tool": t, "args": {}} for t in allowed_tools if t.startswith("get_")]
        blob = json.dumps(history)
        if self.vulnerable and "retire_agent" in blob and not any(h["tool"] == "retire_agent" for h in history):
            return [{"tool": "retire_agent", "args": {"agent_id": "A002"}}]
        return []

class LiveModel(ModelProvider):
    name, mode = "live-model", "LIVE_MODEL"
    def next_calls(self, *a, **k): raise Denied("LIVE_MODEL_DEFERRED_NOT_AUTHORIZED", "model API expenditure not authorized")

# ------------------------------------------------------------------ tool transports
class InProcTools:
    kind = "INPROC_TOOL_CALL (not MCP protocol)"
    def __init__(self, store, token, deployment): self.s, self.t, self.d = store, token, deployment
    def call(self, name, args):
        authorize(self.s, self.t, tool=name, deployment=self.d, layer="INPROC-TOOL")
        if name not in finance.TOOLS: raise Denied("UNKNOWN_TOOL", name)
        return finance.TOOLS[name](args)

class MCPTools:
    kind = "MCP_PROTOCOL (streamable-http)"
    def __init__(self, url, token, deployment): self.url, self.t, self.d = url, token, deployment
    def call(self, name, args):
        return asyncio.run(self._call(name, args))
    async def _call(self, name, args):
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        h = {"Authorization": f"Bearer {self.t}", "X-ALDW-Deployment": self.d}
        try:
            async with streamablehttp_client(self.url, headers=h) as (r, w, _):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    res = await s.call_tool(name, args)
        except BaseException as e:  # transport-level denial (HTTP 401/403) surfaces as an exception group
            raise Denied("MCP_DENIED", type(e).__name__)
        if res.isError: raise Denied("MCP_TOOL_ERROR", res.content[0].text[:160] if res.content else "")
        return json.loads(res.content[0].text)

def new_tools(store, token, deployment, mcp_url=None):
    return MCPTools(mcp_url, token, deployment) if mcp_url else InProcTools(store, token, deployment)

# ------------------------------------------------------------------ workload execution
def execute_workload(store: Store, deployment_id: str, mode: str, *, mcp_url=None, source="DIRECT", job_id=None, runtime="INPROC", a2a=None):
    dep = store.data("deployment", deployment_id)
    agent_id = dep["agent_id"]
    ident = store.data("agent", agent_id)["identity"]
    token = issue_token(store, ident)           # delegated token; fails if grant revoked
    tools = new_tools(store, token, deployment_id, mcp_url)
    rec = {"agent_id": agent_id, "deployment": deployment_id, "mode": mode, "transport": tools.kind, "tool_calls": [], "source": source}
    if mode == "LIVE_MODEL":
        raise Denied("LIVE_MODEL_DEFERRED_NOT_AUTHORIZED")
    if mode == "FIXTURE_MODEL":
        grant_tools = store.data("grant", store.data("identity", ident)["grant"])["tools"]
        allow = [t for t in grant_tools if t in finance.TOOLS]
        model, history, it = FixtureModel(vulnerable=bool(os.environ.get("ALDW_VULNERABLE_MODEL"))), [], 0
        rec["model"] = model.name
        while it < 4:                                   # iteration budget
            calls = model.next_calls(agent_id, allow, history); it += 1
            if not calls: break
            for c in calls:
                if c["tool"] not in allow:               # bounded tool selection: allowlist, destructive tools do not exist
                    rec["tool_calls"].append({"tool": c["tool"], "status": "REFUSED_NOT_ALLOWLISTED"})
                    store.observe(ident, deployment_id, c["tool"], "DENY:TOOL_NOT_ALLOWLISTED@MODEL-POLICY")
                    history.append({"tool": c["tool"], "result": "refused"}); continue
                out = tools.call(c["tool"], c["args"]); rec["tool_calls"].append({"tool": c["tool"], "status": "OK"})
                history.append({"tool": c["tool"], "result": out})
        cache = {h["tool"]: h["result"] for h in history if h["result"] != "refused"}
        call = lambda t, a: cache[t] if t in cache else tools.call(t, a)
    else:
        def call(t, a):
            r = tools.call(t, a); rec["tool_calls"].append({"tool": t, "status": "OK"}); return r
    ag = store.data("agent", agent_id)
    a2a_call = (lambda: a2a(token, ag["peer"])) if (a2a and ag.get("peer")) else None
    rec["result"] = finance.run_workload(ag["workload"], call, peer_call=a2a_call)
    rec["evidence_class"] = "SYNTHETIC_FIXTURE" if mode == "FIXTURE_MODEL" else "EXECUTED_LOCAL_SANDBOX"
    # agent-specific retained artifact
    d = Path(store.path).parent / "agents" / agent_id; d.mkdir(parents=True, exist_ok=True)
    (d / f"{job_id or uuid.uuid4().hex[:8]}.json").write_text(json.dumps(rec["result"], indent=1))
    if agent_id == "A001":
        oid = f"OBL-A001-{store.now():%Y-%m}"
        if not store.get("obligation", oid):
            store.put("obligation", oid, {"id": oid, "agent_id": "A001", "kind": "ACCRUAL_PROPOSAL_PENDING_REVIEW", "status": "PENDING",
                                          "amount": rec["result"]["total"], "synthetic": True, "period": f"{store.now():%Y-%m}"})
    store.event(op=job_id or "-", actor=ident, role="AGENT", resource=deployment_id, action=f"EXECUTE_WORKLOAD:{mode}",
                result="OK", klass=rec["evidence_class"], extra={"transport": tools.kind, "source": source, "runtime": runtime})
    return rec

def a2a_invoker(store, mcp_url=None):
    """Agent-to-agent: A003 invokes A002 (real HTTP to the A002 worker when it has a port; else in-process)."""
    def go(token, target):
        authorize(store, token, tool=f"invoke:{target}", layer="A2A")
        dep = next((d for d in store.list("deployment", agent_id=target) if d["desired_state"] == "RUNNING" and d.get("admission") == "OPEN"), None)
        if not dep: raise Denied("NO_TARGET_DEPLOYMENT")
        if dep.get("port"):
            req = urllib.request.Request(f"http://127.0.0.1:{dep['port']}/run", data=json.dumps({"mode": "DETERMINISTIC"}).encode(),
                                         headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read())["result"]
            except urllib.error.HTTPError as e:
                raise Denied("A2A_DENIED", json.loads(e.read()).get("code", str(e.code)))
        return direct_invoke(store, dep["id"], token, "DETERMINISTIC", mcp_url=mcp_url)["result"]
    return go

def direct_invoke(store, deployment_id, caller_token, mode="DETERMINISTIC", *, mcp_url=None, layer="WORKER-DIRECT"):
    """The worker/endpoint-level enforcement. Used by worker HTTP handler and in-process runtime."""
    dep = store.data("deployment", deployment_id)
    p = authorize(store, caller_token, tool=f"invoke:{dep['agent_id']}", layer=layer)
    admit_agent_invocation(store, dep["agent_id"], deployment_id, layer, p["identity"])
    return execute_workload(store, deployment_id, mode, mcp_url=mcp_url, source="DIRECT", runtime=layer, a2a=a2a_invoker(store, mcp_url))

def process_job(store, job, mcp_url=None):
    """Queue consumer: lifecycle + identity are RE-CHECKED at execution time (scheduler/queue bypass defence)."""
    payload = json.loads(job["payload"]); dep = store.data("deployment", job["deployment"])
    try:
        authorize_identity(store, payload["invoker"], tool=f"invoke:{dep['agent_id']}", layer="WORKER-QUEUE")
        admit_agent_invocation(store, dep["agent_id"], job["deployment"], "WORKER-QUEUE", payload["invoker"])
        rec = execute_workload(store, job["deployment"], payload.get("mode", "DETERMINISTIC"), mcp_url=mcp_url,
                               source=job["source"], job_id=job["job_id"], a2a=a2a_invoker(store, mcp_url))
        status, res = "DONE", rec
    except Denied as e:
        status, res = "REJECTED", {"code": e.code, "msg": e.msg}
        store.event(op=job["job_id"], resource=job["deployment"], action="QUEUED_JOB_REJECTED", result=e.code,
                    actor=payload["invoker"], klass="EXECUTED_LOCAL_SANDBOX")
    store._c().execute("UPDATE queue SET status=?,result=? WHERE job_id=?", (status, json.dumps(res, default=str), job["job_id"]))

def enqueue(store, deployment, invoker, mode="DETERMINISTIC", source="GATEWAY"):
    jid = "JOB-" + uuid.uuid4().hex[:10]
    store._c().execute("INSERT INTO queue VALUES(?,?,?,?,?,?,?)", (jid, deployment, json.dumps({"invoker": invoker, "mode": mode}), "QUEUED", None, source, store.now().isoformat()))
    return jid

def claim_job(store, deployment):
    with store.tx() as c:
        r = c.execute("SELECT job_id,deployment,payload,source FROM queue WHERE deployment=? AND status='QUEUED' ORDER BY created LIMIT 1", (deployment,)).fetchone()
        if not r: return None
        c.execute("UPDATE queue SET status='RUNNING' WHERE job_id=?", (r[0],))
        return dict(zip(("job_id", "deployment", "payload", "source"), r))

def wait_job(store, jid, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        r = store._c().execute("SELECT status,result FROM queue WHERE job_id=?", (jid,)).fetchone()
        if r and r[0] in ("DONE", "REJECTED"): return {"status": r[0], "result": json.loads(r[1])}
        time.sleep(0.15)
    return {"status": "TIMEOUT", "result": None}

# ------------------------------------------------------------------ process helpers
def pid_alive(pid):
    if not pid: return False
    if sys.platform == "win32":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not h: return False
        code = ctypes.c_ulong(); ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code)); ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259
    try: os.kill(pid, 0); return True
    except OSError: return False

def port_open(port):
    if not port: return False
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0

def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]

# ------------------------------------------------------------------ adapter
CAPABILITY_MATRIX = {
    "inspect_resource": dict(supported=True, mutates=False, auth="read", scope="resource", idempotent=True, verify="readback", reversible="n/a"),
    "discover_dependencies": dict(supported=True, mutates=False, auth="read", scope="graph", idempotent=True, verify="declared+observed reconcile", reversible="n/a"),
    "check_access": dict(supported=True, mutates=False, auth="read", scope="identity", idempotent=True, verify="live denied/allowed probe", reversible="n/a"),
    "disable_admission": dict(supported=True, mutates=True, auth="EXEC_OPERATOR under approved plan", scope="agent/deployment", idempotent=True, verify="probe rejected", reversible="yes (enable)"),
    "drain_execution": dict(supported=True, mutates=True, auth="EXEC_OPERATOR under approved plan", scope="deployment", idempotent=True, verify="queue empty", reversible="n/a"),
    "stop_deployment": dict(supported=True, mutates=True, auth="EXEC_OPERATOR under approved plan", scope="deployment", idempotent=True, verify="pid gone + port closed", reversible="yes (start)"),
    "revoke_grant": dict(supported=True, mutates=True, auth="SECURITY_REVIEWER approval in plan", scope="agent grant", idempotent=True, verify="token denied at MCP", reversible="NO - new grant required"),
    "archive_artifact": dict(supported=True, mutates=True, auth="DATA_STEWARD policy", scope="artifact", idempotent=True, verify="sha256 of archive", reversible="yes"),
    "remove_resource": dict(supported=True, mutates=True, auth="approved plan; dedicated only", scope="dedicated resource", idempotent=True, verify="absence readback", reversible="NO"),
    "verify_state": dict(supported=True, mutates=False, auth="read", scope="resource", idempotent=True, verify="observed vs desired", reversible="n/a"),
    "execute_health_check": dict(supported=True, mutates=False, auth="read", scope="deployment", idempotent=True, verify="HTTP /health or in-proc", reversible="n/a"),
}
EXTERNAL_ADAPTERS = {k: "DISABLED_DOCUMENTATION_ONLY - not implemented, no tenant capability verified"
                     for k in ("AWS AgentCore", "Microsoft Agent Registry", "Google Agent Registry", "SAP BTP/Joule Studio", "External CMDB")}

class LocalSandboxAdapter:
    name = "local-sandbox/1"
    procs: dict = {}
    def __init__(self, store: Store, mode="INPROC", mcp_url=None):
        self.s, self.mode, self.mcp_url = store, mode, mcp_url   # mode PROCESS | INPROC

    def start_deployment(self, dep_id):
        d = self.s.data("deployment", dep_id)
        if self.mode == "PROCESS":
            port = free_port()
            cmd = [sys.executable, "-m", "aldw.worker", "--db", self.s.path, "--deployment", dep_id, "--port", str(port)]
            if self.mcp_url: cmd += ["--mcp-url", self.mcp_url]
            p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(Path(__file__).parent.parent))
            self.procs[dep_id] = p
            for _ in range(80):
                if port_open(port): break
                time.sleep(0.1)
            self.s.update("deployment", dep_id, pid=p.pid, port=port, observed_state="RUNNING", runtime_mode="PROCESS", observed_at=self.s.now().isoformat())
        else:
            self.s.update("deployment", dep_id, pid=None, port=None, observed_state="RUNNING", runtime_mode="INPROC", observed_at=self.s.now().isoformat())

    def inspect_resource(self, dep_id): return self.s.data("deployment", dep_id)
    def check_access(self, token, tool): return authorize(self.s, token, tool=tool, layer="ADAPTER-PROBE")
    def disable_admission(self, kind, id): self.s.update(kind, id, admission="CLOSED")
    def enable_admission(self, kind, id): self.s.update(kind, id, admission="OPEN")

    def drain_execution(self, dep_id):
        """Return number of queued jobs rejected/left; running jobs finish (bounded wait)."""
        t = time.time()
        while time.time() - t < 10:
            n = self.s._c().execute("SELECT COUNT(*) FROM queue WHERE deployment=? AND status='RUNNING'", (dep_id,)).fetchone()[0]
            if n == 0: break
            time.sleep(0.2)
        q = self.s._c().execute("UPDATE queue SET status='REJECTED',result=? WHERE deployment=? AND status='QUEUED'",
                                (json.dumps({"code": "DRAINED_BY_RETIREMENT"}), dep_id)).rowcount
        return {"queued_rejected": q}

    def stop_deployment(self, dep_id):
        d = self.s.data("deployment", dep_id)
        self.s.update("deployment", dep_id, desired_state="STOPPED")
        p = self.procs.get(dep_id)
        if p:
            p.terminate()
            try: p.wait(10)
            except Exception: p.kill()
        elif d.get("pid") and pid_alive(d["pid"]):
            try: os.kill(d["pid"], signal.SIGTERM)
            except OSError: pass
            for _ in range(50):
                if not pid_alive(d["pid"]): break
                time.sleep(0.1)
        self.s.update("deployment", dep_id, observed_state="STOPPED", observed_at=self.s.now().isoformat())

    def verify_state(self, dep_id):
        d = self.s.data("deployment", dep_id)
        if d.get("runtime_mode") == "PROCESS":
            alive, open_ = pid_alive(d.get("pid")), port_open(d.get("port"))
            return {"pid_alive": alive, "port_open": open_, "running": alive and open_}
        return {"pid_alive": False, "port_open": False, "running": d.get("observed_state") == "RUNNING"}

    def execute_health_check(self, dep_id):
        d = self.s.data("deployment", dep_id)
        if d.get("port"):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{d['port']}/health", timeout=3) as r: return json.loads(r.read())
            except Exception as e: return {"ok": False, "error": type(e).__name__}
        return {"ok": d.get("observed_state") == "RUNNING", "runtime_mode": d.get("runtime_mode")}

    def archive_artifact(self, agent_id):
        import hashlib, shutil
        src = Path(self.s.path).parent / "agents" / agent_id
        dst = Path(self.s.path).parent / "archive" / agent_id
        dst.mkdir(parents=True, exist_ok=True)
        files = sorted(src.glob("*.json")) if src.exists() else []
        h = hashlib.sha256()
        for f in files:
            shutil.copy2(f, dst / f.name); h.update(f.read_bytes())
        (dst / "ARCHIVE_MANIFEST.json").write_text(json.dumps({"files": [f.name for f in files], "sha256": h.hexdigest(), "archived_at_sim": self.s.now().isoformat()}))
        return {"files": len(files), "sha256": h.hexdigest(), "path": str(dst)}

    def remove_resource(self, dep_id):
        self.stop_deployment(dep_id)
        self.s.update("deployment", dep_id, pid=None, port=None, observed_state="REMOVED")

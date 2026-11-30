"""End-to-end A001 retirement through the control-plane HTTP API against the live stack (real MCP + worker processes).
Usage: python scripts/e2e_api.py <api_url> <keyfile>   -> prints a JSON evidence summary (exit 1 on any failed expectation)."""
import json, sys, httpx
api, kf = sys.argv[1], sys.argv[2]
K = json.load(open(kf)); fails = []; log = []
def call(u, m, p, b=None, ok=(200,)):
    r = httpx.request(m, api + p, headers={"X-ALDW-Key": K[u]}, json=b, timeout=180)
    log.append((u, m, p, r.status_code))
    if r.status_code not in ok: fails.append((u, p, r.status_code, r.text[:200]))
    return r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text
def expect(name, cond):
    log.append(("CHECK", name, bool(cond)))
    if not cond: fails.append(("CHECK", name))
W = {w["deployment"]: w for w in call("auditor", "GET", "/workers")}
old_pid = W["DEP-A001-V1"]["pid"]
rid = call("owner.finance", "POST", "/retirements", {"scope_type": "AGENT", "target": "A001", "reason": "e2e: replaced by manual SOP"})["id"]
call("exec.operator", "POST", f"/retirements/{rid}/assess", ok=(200,))
for s_, t_ in [("EXT-CLOSE", "A001"), ("EXT-CLOSE", "COMP-ART-A001")]:
    call("owner.finance", "POST", "/consumers/ack", {"source": s_, "target": t_, "arrangement": "manual accrual SOP-A001"})
call("exec.operator", "POST", f"/retirements/{rid}/assess")
for u in ("owner.finance", "sec.reviewer", "change.approver"): call(u, "POST", f"/retirements/{rid}/approve")
call("auditor", "POST", f"/retirements/{rid}/run", {}, ok=(403,))               # unauthorized run rejected
out = call("exec.operator", "POST", f"/retirements/{rid}/run", {})
expect("waits for brownout", out.get("waiting") == "BROWNOUT_IN_PROGRESS")
call("exec.operator", "POST", "/clock/advance", {"days": 4})
out = call("exec.operator", "POST", f"/retirements/{rid}/run", {})
expect("waits for obligations", out.get("waiting") == "OBLIGATIONS_OPEN")
for o in call("auditor", "GET", "/obligations"):
    if o["status"] == "PENDING": call("owner.finance", "POST", f"/obligations/{o['id']}/resolve", {"resolution": "TRANSFERRED_TO_REPLACEMENT"})
out = call("exec.operator", "POST", f"/retirements/{rid}/run", {})
expect("reaches VERIFYING", out.get("state") == "VERIFYING")
call("exec.operator", "POST", f"/retirements/{rid}/close", ok=(403,))              # executor cannot close
clo = call("validator.indep", "POST", f"/retirements/{rid}/close")
expect("closure accepted", clo.get("accepted") is True)
ag = {a["id"]: a for a in call("auditor", "GET", "/agents")}
expect("A001 RETIRED, A002/A003 PRODUCTION", ag["A001"]["lifecycle_state"] == "RETIRED" and ag["A002"]["lifecycle_state"] == ag["A003"]["lifecycle_state"] == "PRODUCTION")
W2 = {w["deployment"]: w for w in call("auditor", "GET", "/workers")}
expect("A001 worker process gone", not W2["DEP-A001-V1"]["verify"]["pid_alive"] and not W2["DEP-A001-V1"]["verify"]["port_open"] and old_pid)
expect("survivor workers alive", all(W2[d]["verify"]["running"] for d in ("DEP-A002-V1", "DEP-A002-V2", "DEP-A003-V1")))
r = call("exec.operator", "POST", "/execute/A002", {"agent_id": "A002"}); expect("A002 runs over MCP protocol", r["transport"].startswith("MCP_PROTOCOL"))
r = call("exec.operator", "POST", "/execute/A001", {"agent_id": "A001"}, ok=(403, 422)); expect("A001 execution denied", "code" in r)
ev = call("auditor", "POST", "/evidence/export")
print(json.dumps({"retirement": rid, "checks": [l for l in log if l[0] == "CHECK"], "failures": fails, "evidence_export": ev["dir"], "chain_head": ev["chain_head"], "events": ev["event_count"]}, indent=1))
sys.exit(1 if fails else 0)

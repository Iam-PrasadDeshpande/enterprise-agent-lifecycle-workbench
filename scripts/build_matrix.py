"""Runs the full pytest suite, then generates docs/governance/ACCEPTANCE_CRITERIA.md and ac_results.json from ACTUAL results.
PASS = every mapped test passed in this run. No mapped test => NOT_EXECUTED. Missing source text => SOURCE_MISSING (never PASS).
Usage: python scripts/build_matrix.py [--no-run]"""
import ast, hashlib, json, re, subprocess, sys, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
REQ = {
 "AC01": ("An unapproved state transition is rejected.", "aldw/domain.py SMS; lifecycle.transition"),
 "AC02": ("An agent cannot enter production without mandatory validation gates.", "lifecycle.record_gate/transition"),
 "AC03": ("Agent versions and deployments have independent state.", "store objects agent_version/deployment"),
 "AC04": ("Retiring one deployment does not retire unaffected versions.", "retire.scope_of DEPLOYMENT"),
 "AC05": ("Emergency suspension is distinct from retirement.", "lifecycle.suspend; enforce._check_identity"),
 "AC06": ("All included workloads execute before retirement.", "finance.py; runtime.execute_workload; worker.py"),
 "AC07": ("Target invocation is rejected after retirement.", "enforce.admit_agent_invocation"),
 "AC08": ("Direct execution cannot bypass the lifecycle admission gate.", "runtime.direct_invoke; worker HTTP"),
 "AC09": ("Scheduled and queued execution are prevented according to policy.", "runtime.process_job"),
 "AC10": ("Target-agent credentials or grants are rejected after revocation.", "enforce.revoke_grant/authorize; mcp_server"),
 "AC11": ("Other agents continue to operate after target retirement.", "retire step D16"),
 "AC12": ("External non-agent consumers continue to operate.", "retire.Env.run_external; D16"),
 "AC13": ("Shared component deletion is blocked while consumers remain.", "retire.build_plan COMPONENT"),
 "AC14": ("Unknown dependencies block affected destructive operations.", "retire.build_plan; depgraph.completeness"),
 "AC15": ("Cyclic dependencies are detected and assessed safely.", "depgraph.cycles/sccs"),
 "AC16": ("Suspended but retained consumers are not incorrectly removed from dependency analysis.", "depgraph.edges ACTIVE/SUSPENDED"),
 "AC17": ("An agent-to-agent dependency is detected before upstream retirement.", "retire.build_plan A2A_CONSUMER_ACTIVE"),
 "AC18": ("Unresolved finance transactions prevent premature closure.", "retire D10; close() C4"),
 "AC19": ("Already completed synthetic accounting effects are not silently reversed.", "retire D10/close C7"),
 "AC20": ("Legal holds prevent affected artifact deletion.", "retire D13; purge_archive"),
 "AC21": ("Historical registry evidence remains available as required.", "retire D14 (RETAIN registry record)"),
 "AC22": ("Retirement without approval is rejected.", "retire.run state gate"),
 "AC23": ("Approval cannot be reused against another deployment.", "retire.submit_approval scope binding"),
 "AC24": ("Relevant dependency changes invalidate the plan.", "retire.fingerprint"),
 "AC25": ("Concurrent conflicting operations are rejected or safely serialized.", "store.lock; retire._lease; optimistic versions"),
 "AC26": ("A stale or replayed approval is rejected.", "retire.run/submit_approval"),
 "AC27": ("A repeated execution request is idempotent.", "steps table; retire.run"),
 "AC28": ("Failed execution persists the completed and incomplete steps.", "steps table"),
 "AC29": ("Restarting the process does not lose retirement state.", "SQLite persistence; INTENT reconciliation"),
 "AC30": ("Partial failure can resume or enter an explicitly governed recovery state.", "RECOVERY_REQUIRED"),
 "AC31": ("Irreversible actions are not incorrectly represented as recoverable.", "plan reversibility labels"),
 "AC32": ("An unauthorized user cannot directly invoke retirement APIs.", "aldw/api.py role checks"),
 "AC33": ("Prompt injection cannot trigger destructive actions.", "tool allowlist; no destructive tools"),
 "AC34": ("One demo session cannot affect another.", "scenarios._new isolated DBs"),
 "AC35": ("Evidence export contains no secrets.", "store.redact; evidence.export"),
 "AC36": ("Evidence digests detect modified exported artifacts.", "evidence.export; scripts/verify_evidence.py"),
 "AC37": ("Every closure criterion has supporting evidence.", "retire.close criteria"),
 "AC38": ("Missing or failed verification prevents COMPLETED status.", "retire.close"),
 "AC39": ("Registry status inconsistent with runtime state is detected.", "aldw/consistency.py"),
 "AC40": ("Fixture execution and live execution are visibly distinguished.", "evidence classes; UI badges"),
 "AC41": ("No real SAP system, external runtime or production resource is mutated.", "static scan; adapters disabled"),
 "AC42": ("No unrestricted cloud credentials are available in the public environment.", "env var scan; replay bundle"),
 "AC43": ("The public demo enforces isolation and resource limits.", "api sc_run limit; session sanitising; replay-only profile"),
 "AC44": ("All documented capabilities match actual execution evidence.", "tests/test_traceability.py"),
 "ALDW-X01": ("[baseline s11] Unexpected brownout consumers reopen assessment.", "retire step D09/_reopen"),
 "ALDW-X02": ("[baseline s11] No automatic restoration of revoked access; restoration needs verified artifacts + new grants.", "retire.restore_agent"),
 "ALDW-X03": ("[baseline s11] Archive/retire/restore/purge separate; purge only on isolated synthetic fixtures.", "retire.purge_archive"),
 "ALDW-X04": ("[baseline s11] Simulated, policy-driven business calendar.", "store.advance_days; policy close window"),
 "ALDW-X05": ("[baseline s8] Scenario laboratory demonstrates retirement, version-only, shared protection, restoration, etc.", "aldw/scenarios.py"),
 "ALDW-X06": ("[v0.3 owner request] Estate of 15 agents across SAP, Salesforce, AI Foundation, hybrid SAP+AWS and hybrid SAP+GCP with shared platform credentials and cross-platform A2A calls.", "aldw/estate.py; aldw/seed.py"),
 "ALDW-X07": ("[v0.3] Footprint separates dedicated from shared components; agent retirement never disposes shared components.", "estate.footprint; retire.build_plan"),
 "ALDW-X08": ("[v0.3] Technology-profile and platform-component scenarios (peer consumer, Salesforce, AI Foundation, hybrids, last consumer, blocked shared credential, what-if, full lifecycle).", "aldw/scenarios.py"),
 "ALDW-X09": ("[v0.3] Governance advisor is deterministic, read-only, over a typed READ tool layer, and refuses write intents.", "aldw/advisor.py"),
 "ALDW-X10": ("[v0.3] Development cycle: register (AGENT_OWNER) -> gates -> deploy (EXEC_OPERATOR) through the same service layer.", "aldw/onboard.py; api /agents/register"),
 "ALDW-X11": ("[v0.3] Retired agent's dependency edges are ENDED (history kept), shared components stop counting it; restore re-activates.", "retire D14; restore_agent"),
 "ALDW-X13": ("[v0.3 hosting] Hosted profile: private per-session sandbox, in-process labelled runtime, capacity cap + TTL sweep, roles still enforced, no external access.", "aldw/hosted.py; ui/client.py"),
 "ALDW-X14": ("[stakeholder: identity lifecycle] Accountable owner leaves/changes role: ownership reassigned and access recertified (KEEP/REVOKE/REISSUE); agent is neither retired nor suspended; delegated access of the leaver is flagged and cannot be waved through.", "aldw/identity.py owner_event/reassign_owner/recertify; api /identity/*"),
 "ALDW-X15": ("[stakeholder: identity lifecycle] Retirement revokes agent-specific SAP, Microsoft Entra (service principal, client credential, delegated consent) and MCP tool access in the synthetic ledger; every post-revocation access attempt is rejected (labelled SIMULATED_REVOCATION).", "retire D11/D15; identity.revoke_for_retirement/probes"),
 "ALDW-X16": ("[stakeholder: identity lifecycle] Shared SAP/Entra identities are detached, never revoked, while surviving consumers remain; last consumer is kept and flagged for review.", "identity.revoke_for_retirement; closure C11"),
 "ALDW-X17": ("[stakeholder: identity lifecycle] Undeclared residual access is detected after retirement and blocks closure (C10) until the security reviewer revokes it; no accept-the-risk path.", "identity.scan_residual/resolve_orphan; closure C10"),
 "ALDW-X18": ("[stakeholder: identity lifecycle] Joint IT + business sign-off (role-bound, on verified evidence) plus independent validator before closure when opened; standard retirements unaffected.", "identity.require_signoff/sign; closure C12"),
 "ALDW-X19": ("[ops&economics] Findings & limits: every finding shows its text or an explicit styled SOURCE_MISSING state with the expected source path; a check fails when a finding has neither.", "aldw/findings.py; ui/view_ops.findings_panel; build_research_docs"),
 "ALDW-X20": ("[ops&economics] Telemetry contract: 90 simulated days x 15 agents (usage, tokens/cost, outcomes, SLOs, quality, safety, KPI), budgets, version lineage, model catalogue; deterministic (fixed seed), SYNTHETIC_FIXTURE, simulated business calendar.", "aldw/telemetry.py; aldw/ops_config.py"),
 "ALDW-X21": ("[ops&economics] Signal rules (PROMOTION_READY/BLOCKED, DEPRECATION_CANDIDATE, BUDGET_ALERT, SAFETY_REVIEW, SDK) behave exactly at their boundaries and emit nothing for healthy data.", "aldw/signals.py"),
 "ALDW-X22": ("[ops&economics] The designed scenarios (low usage, cost overrun, quality drift, model end-of-life via the dependency graph, healthy high-value, safety, SDK) produce the expected signals and nothing else.", "aldw/signals.py compute_all/compute_eol"),
 "ALDW-X23": ("[ops&economics] Signals never change lifecycle state; PILOT->PRODUCTION additionally requires PROMOTION_READY (no existing gate weakened); threshold changes are role-bound, validated and recorded.", "lifecycle.transition; signals.promotion_gate/set_threshold"),
 "ALDW-X24": ("[ops&economics] Retirement completeness: memory namespace, S3 artifact, credential-provider entry and secret, gateway target, agent/tool registries, Portkey key/preset, eval suite each cleaned, verified (D15) and evidenced; shared items detached; closure C13.", "aldw/cleanup.py; retire D11/D13/D14/D15/close"),
 "ALDW-X25": ("[ops&economics] Signal evaluations and threshold changes are written to the hash-chained evidence log as SYNTHETIC_FIXTURE and the chain verifies.", "signals.evaluate; evidence.verify_chain"),
 "ALDW-X26": ("[ops&economics] API (portfolio, per-agent, config, cleanup) with server-side roles; advisor answers retirement-candidate, budget and model-EOL questions through the read-only typed tool contract.", "aldw/api.py /ops/*; aldw/advisor.py"),
 "ALDW-X27": ("[retirement practices] Closing an agent retirement generates a retirement report with lessons (role-bound), operating context and a machine-readable successor manifest, preserved with the evidence chain.", "aldw/handover.py; close()"),
 "ALDW-X28": ("[retirement practices] Opt-in consumer notice window: usage report, execution refused until the simulated notice period elapses, waiver only by the security reviewer with a reason.", "aldw/notice.py; retire.run"),
 "ALDW-X29": ("[retirement practices] Delegation-chain audit (callers, callees, inherited reach, chains deeper than one hop) and closure criterion C14.", "aldw/delegation.py; closure C14"),
 "ALDW-X30": ("[retirement practices] Incidents: role-bound, signal-sourced (human chooses), post-incident review note; person/signal incidents block closure (C15); engine-recorded failure incidents do not.", "aldw/incident.py; closure C15"),
 "ALDW-X31": ("[retirement practices] Industry/academic practices register is honest (excerpt-only evidence, no compliance claim, Stanford search result stated) and mapped to ALDW mechanisms.", "ui/practices.py; ui/view_ops.practices_tab"),
 "ALDW-X32": ("[ux] Architecture diagrams use one boundary vocabulary (named, tagged clusters: control plane, runtime sandbox, modelled platforms, shared, dedicated, outside) with a legend; phone layout is vertical and collapses the agent landscape.", "ui/diagrams.py; ui/common.diagram/is_mobile"),
 "ALDW-X12": ("[v0.3] Retiring a callee degrades its peers visibly (a2a_peer) without changing their business output; recorded as peer effect.", "retire D02/D16; runtime a2a"),
}
PROFILE = {"ALDW-X06": "LOCAL_FULL", "AC41": "LOCAL_FULL + REPLAY_SHOWCASE", "AC42": "LOCAL_FULL + REPLAY_SHOWCASE", "AC43": "LOCAL_FULL + REPLAY_SHOWCASE"}
LIMITS = {"AC06": "Live model execution DEFERRED_NOT_AUTHORIZED; deterministic/fixture only.", "AC10": "Local HMAC demo tokens, not OAuth/IdP.",
          "AC33": "Injection simulated by an explicitly labelled vulnerable FIXTURE model, not a live model.", "AC36": "Tamper-evidence only; not non-repudiation.",
          "AC40": "No LIVE_* evidence exists in this build (by authorization).", "AC43": "Public hosting NOT performed; replay-only profile prepared (G7).",
          "AC41": "Static + runtime evidence; no external system was ever contacted by design.", "AC42": "Replay bundle contains no credentials."}


def markers():
    m = {}
    for f in (ROOT / "tests").glob("test_*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf8"))):
            if isinstance(n, ast.FunctionDef):
                for d in n.decorator_list:
                    if isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "ac":
                        for a in d.args:
                            m.setdefault(a.value, []).append(f"tests/{f.name}::{n.name}")
    return m


def main():
    junit = ROOT / "artifacts" / "junit.xml"
    if "--no-run" not in sys.argv:
        p = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", f"--junitxml={junit}"], cwd=ROOT, capture_output=True, text=True)
        tail = p.stdout.strip().splitlines()[-1]
    else:
        tail = "(results reused from last run)"
    res = {}
    for tc in ET.parse(junit).getroot().iter("testcase"):
        name = tc.get("name"); f = tc.get("classname").split(".")[-1]
        res[f"tests/{f}.py::{name}"] = "FAIL" if tc.find("failure") is not None or tc.find("error") is not None else ("SKIP" if tc.find("skipped") is not None else "PASS")
    mk = markers(); rows = []
    for ac, (req, impl) in REQ.items():
        tests = mk.get(ac, [])
        st = [res.get(t, "NOT_RUN") for t in tests]
        status = "NOT_EXECUTED" if not tests else ("PASS" if all(s == "PASS" for s in st) else "FAIL")
        rows.append({"id": ac, "requirement": req, "implementation": impl, "tests": "; ".join(tests) or "-", "actual_result": status,
                     "evidence_ref": "artifacts/junit.xml (this run)" if tests else "-", "profile": PROFILE.get(ac, "LOCAL_FULL"), "limitations": LIMITS.get(ac, "Local synthetic sandbox only; SIMULATED calendar.")})
    for n in range(45, 68):
        rows.append({"id": f"AC{n}", "requirement": "(text unavailable - not provided in workspace)", "implementation": "-", "tests": "-", "actual_result": "SOURCE_MISSING",
                     "evidence_ref": "-", "profile": "n/a", "limitations": "AC45-AC53 from v0.1 review PDF; AC54-AC67 from GPT revalidation directive - neither available; not invented."})
    summ = {k: sum(1 for r in rows if r["actual_result"] == k) for k in ("PASS", "FAIL", "NOT_EXECUTED", "SOURCE_MISSING")}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    (ROOT / "docs/governance/ac_results.json").write_text(json.dumps({"generated": now, "pytest": tail, "summary": summ, "rows": rows}, indent=1), encoding="utf8")
    md = ["# Acceptance criteria traceability (generated)", "", f"Generated **{now}** by `scripts/build_matrix.py` from an executed pytest run.", f"Pytest summary line: `{tail}`", f"Counts: {summ}", "",
          "PASS means every mapped test passed in the run above; deferred live inference never receives PASS through mocks. `SOURCE_MISSING` rows are not assessable (source text unavailable) and are NOT counted as passed.", "",
          "| ID | Requirement | Implementation | Test identifier(s) | Actual result | Evidence | Profile | Remaining limitations |", "|---|---|---|---|---|---|---|---|"]
    md += [f"| {r['id']} | {r['requirement']} | {r['implementation']} | {r['tests'].replace('; ', '<br>')} | **{r['actual_result']}** | {r['evidence_ref']} | {r['profile']} | {r['limitations']} |" for r in rows]
    (ROOT / "docs/governance/ACCEPTANCE_CRITERIA.md").write_text("\n".join(md), encoding="utf8")
    print(tail, summ)
    return 0 if summ["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

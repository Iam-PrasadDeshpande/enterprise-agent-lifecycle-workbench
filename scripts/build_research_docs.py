"""Generates research/governance registers (CSV + Markdown) from curated data + FETCH_LOG.csv retrieval evidence.
Findings below are limited to text actually present in the fetched page extracts (artifacts/research/*.txt);
anything not readable is marked ACCESS_LIMITED / UNVERIFIED. Re-run after scripts/research_fetch.py."""
import csv
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "docs" / "research"; G = ROOT / "docs" / "governance"
fetch = {r["id"]: r for r in csv.DictReader(open(R / "FETCH_LOG.csv", encoding="utf8"))}

# id, publisher, title, section, class, finding, limitation, decisions, status
S = [
 ("R01", "AWS", "Agentic AI Lens - AGENTOPS03", "AGENTOPS03", "VENDOR_DOCUMENTED", "Agents need a documented owner, lifecycle state and transition criteria 'from initial development through to clean decommissioning'; portfolio rationalization (retirement/consolidation) is evidence-driven; agents without owners/lifecycle states stall retirement and incident response.", "AWS-specific guidance; no implementation prescribed.", "AP02, ADR-001/002; owner + state on every agent", "VERIFIED_PAGE_READ"),
 ("R02", "AWS", "AGENTOPS03-BP01", "Desired outcome / implementation guidance", "VENDOR_DOCUMENTED", "Lifecycle stages development/pilot/production/deprecated/decommissioned with transition criteria; registry feeds 'decommissioning dependency analysis'; emergency termination switch revokes permissions and halts operations; decommissioning leaves 'no orphaned resources, dangling permissions, or undocumented dependencies'.", "Best-practice text, not a certifiable standard.", "Agent lifecycle SM; emergency suspension distinct from retirement (AC05); dependency-aware retirement", "VERIFIED_PAGE_READ"),
 ("R03", "NIST", "AI RMF Core", "Core functions", "STANDARD_DOCUMENTED", "Core = GOVERN, MAP, MEASURE, MANAGE; GOVERN is cross-cutting and infused throughout; actions are not a checklist or ordered steps.", "Voluntary framework; newer companion guidance not exhaustively checked.", "Governance across all lifecycle states; not presented as a checklist", "VERIFIED_PAGE_READ"),
 ("R04", "NIST", "AI RMF Playbook - GOVERN", "GOVERN 1.7", "STANDARD_DOCUMENTED", "GOVERN 1.7: processes for decommissioning/phasing out AI systems safely without increasing risk; irregular or indiscriminate deletion may be inappropriate (regulatory/legal/security investigations).", "Suggested actions only; Playbook is non-prescriptive.", "Archive-before-purge, legal-hold block, separated purge (ADR-008, AC20)", "VERIFIED_PAGE_READ"),
 ("R05", "Microsoft", "Agent actions in the M365 admin center", "Agent actions; limitations", "VENDOR_DOCUMENTED", "Actions include block/unblock, delete with 30-day recovery window, restore, permanent delete, start/stop (Foundry), assign owner; approving/blocking an agent 'doesn't necessarily grant or revoke connected-service permissions or credentials'; actions on a plugin don't apply to shared MCP servers/connections.", "Microsoft 365 scope only.", "Agent and component retirement are separate (ADR-003); grant revocation explicit (D11)", "VERIFIED_PAGE_READ"),
 ("R06", "Google Cloud", "Agent Registry - manage agents", "Overview", "VENDOR_DOCUMENTED", "Registry lets you list, update metadata/endpoint of manually registered agents and remove agents no longer in use.", "Auto vs manual registration semantics only partially read.", "Registry record is separate from runtime (ADR-004)", "PARTIAL_PAGE_READ"),
 ("R07", "Google Cloud", "Gemini Enterprise Agent Platform - agents", "Navigation/overview", "VENDOR_DOCUMENTED", "Page set lists Agent Identity, Agent Gateway routing, Agent Runtime and registry components (navigation text only).", "Body content not analysed in depth; no lifecycle claim relied on.", "Supports separate identity/gateway/runtime/registry components only", "PARTIAL_PAGE_READ"),
 ("R08", "SAP", "Joule Studio - undeployment", "-", "UNVERIFIED", "NOT READ: SAP Help Portal returned a 35-character JavaScript shell.", "Requires browser rendering; do not infer SAP tenant behaviour.", "No ALDW decision depends on R08", "ACCESS_LIMITED"),
 ("R09", "OpenAI", "Build an Agent Improvement Loop with Traces, Evals, and Codex", "Title/overview", "VENDOR_DOCUMENTED", "Cookbook describes an improvement loop built on traces and evals.", "Body not analysed in depth.", "Execution traces retained as evidence (supports, not prescribes)", "PARTIAL_PAGE_READ"),
 ("R10", "AWS", "Prompt, agent, and model lifecycle management", "Best practices", "VENDOR_DOCUMENTED", "'Prompts are as critical as code. Versioning enables rollback when behavior changes' and provides an audit trail.", "Serverless-on-AWS context.", "Prompt/version objects are first-class (agent_version, prompt_version)", "VERIFIED_PAGE_READ"),
 ("R11", "Government of Canada", "AI Security Risk Management Framework", "Scope", "FRAMEWORK_DERIVED", "Covers the AI lifecycle 'from design, deployment, operation, monitoring and decommissioning' for departments; expects baseline Treasury Board security requirements.", "Government-department context; detailed retirement clauses not extracted.", "Decommissioning in scope of security risk management", "PARTIAL_PAGE_READ"),
 ("R12", "ISO/IEC", "ISO/IEC 5338:2023 AI system life cycle processes", "-", "UNVERIFIED", "NOT READ: ISO site returned an anti-bot challenge (HTTP 403). No full-text access.", "Do not claim review, alignment or compliance.", "No requirement attributed to ISO/IEC 5338", "ACCESS_LIMITED"),
 ("R13", "ISO/IEC", "ISO/IEC 42001:2023 AI management systems", "-", "UNVERIFIED", "NOT READ: HTTP 403 anti-bot challenge.", "No compliance/certification claim.", "None", "ACCESS_LIMITED"),
 ("R14", "Anthropic", "Building effective agents", "Workflows vs agents", "VENDOR_DOCUMENTED", "Workflows: LLMs/tools orchestrated through predefined code paths; agents: LLMs dynamically direct their own process and tool usage.", "Design guidance, not governance guidance.", "Deterministic adapters vs model-capable mode (ADR-007); no mocked-as-live claims", "VERIFIED_PAGE_READ"),
 ("R15", "OWASP", "Top 10 for Agentic Applications 2026", "Index", "FRAMEWORK_DERIVED", "Index lists ASI01 Agent Goal Hijack, ASI02 Tool Misuse and Exploitation and further ASI categories.", "Only index page text read.", "Threat-model mapping (prompt injection -> AC33; tool misuse -> allowlist)", "PARTIAL_PAGE_READ"),
 ("R16", "OWASP", "ASI03 Identity and Privilege Abuse", "Description", "FRAMEWORK_DERIVED", "Abuse of delegation chains, role inheritance and cached credentials; attribution gap makes least privilege hard to enforce.", "Mitigation section not extracted.", "Distinct agent identities, delegated tokens, revocation, cached-token probes (AC10, D15)", "VERIFIED_PAGE_READ"),
 ("R17", "AWS", "DeleteAgentRuntime API", "Request/response", "VENDOR_DOCUMENTED", "Deletes a runtime or a single version (version qualifier); returns HTTP 202 with status including DELETING/DELETE_FAILED, i.e. asynchronous completion with a failure state.", "Idempotency semantics not stated in extract.", "Version-scoped retirement (AC04); intent vs observed completion separation (ADR-008)", "VERIFIED_PAGE_READ"),
 ("A01", "MCP", "Specification - Versioning and Compatibility (lifecycle)", "Lifecycle", "STANDARD_DOCUMENTED", "Current spec text states there is no negotiation handshake: every request carries its protocol version.", "Page title differs from requested lifecycle URL; SDK 1.29.1 used locally.", "Stateless streamable-http MCP server (ADR-014)", "PARTIAL_PAGE_READ"),
 ("A02", "MCP", "Specification - Authorization", "References", "STANDARD_DOCUMENTED", "Authorization builds on OAuth 2.0 RFCs (e.g. RFC 8707 resource indicators, RFC 9728).", "ALDW uses local HMAC demo tokens, NOT MCP OAuth.", "Documented gap: token model is a project simplification", "PARTIAL_PAGE_READ"),
 ("A03", "OpenTelemetry", "GenAI agent spans semantic conventions", "-", "UNVERIFIED", "Page returned a 'Moved' notice only.", "No OTel instrumentation implemented in v0.2.", "Not adopted (deferred)", "ACCESS_LIMITED"),
 ("A04", "Streamlit", "Community Cloud app dependencies", "-", "UNVERIFIED", "HTTP 404 at requested URL; persistence claims for Community Cloud NOT verified.", "Do not assume local-disk durability on Community Cloud.", "Public showcase is replay-only with no persistence dependency", "ACCESS_LIMITED"),
]
cols = ["source_id", "publisher", "document_title", "exact_url", "fetched_page_title", "http_last_modified_header_not_a_revision_date", "retrieved_utc", "http_status", "content_sha256_16", "classification", "section", "verified_finding", "applicability_limitations", "architecture_decisions_supported", "evidence_status"]
rows = []
for sid, pub, title, sec, cl, fin, lim, dec, st in S:
    f = fetch[sid]
    rows.append([sid, pub, title, f["url"], f["title"].replace("&nbsp;", " ").replace("\n", " ")[:90], f["last_modified_header"] or "not stated by page/headers", f["retrieved_utc"][:19] + "Z", f["http_status"], f["sha256"], cl, sec, fin, lim, dec, st])
with open(R / "SOURCE_REGISTER.csv", "w", newline="", encoding="utf8") as fh:
    csv.writer(fh).writerows([cols] + rows)
with open(R / "SOURCE_REGISTER.csv", encoding="utf8") as _:
    pass
# the UI expects evidence_status column
import pandas as pd
d = pd.read_csv(R / "SOURCE_REGISTER.csv"); d["evidence_status"] = d["evidence_status"]; d.to_csv(R / "SOURCE_REGISTER.csv", index=False)
md = ["# Source register", "", "Generated by `scripts/build_research_docs.py` from `FETCH_LOG.csv` (HTTP retrieval evidence) plus curated findings limited to text present in the fetched extracts.",
      "Dates: HTTP Last-Modified headers are recorded as retrieved but are NOT treated as publication/revision dates; none are invented. Classification vocabulary: VENDOR_DOCUMENTED / STANDARD_DOCUMENTED / FRAMEWORK_DERIVED / ENGINEERING_INFERENCE / PROJECT_DECISION / UNVERIFIED.", "",
      "| ID | Publisher | Document | Class | Evidence status | Retrieved (UTC) | Verified finding | Limitation |", "|---|---|---|---|---|---|---|---|"]
for r in rows:
    md.append(f"| {r[0]} | {r[1]} | [{r[2]}]({r[3]}) | {r[9]} | **{r[14]}** | {r[6]} | {r[11]} | {r[12]} |")
md += ["", "## Access limitations (must stay visible)", "- **R08 SAP Joule Studio**, **R12 ISO/IEC 5338**, **R13 ISO/IEC 42001**, **A03 OpenTelemetry**, **A04 Streamlit persistence** could not be read; nothing is claimed from them.",
       "- No ISO compliance, certification or industry-standard status is claimed for ALDW.", "- Additional research areas named in the master prompt (Foundry, ADK, Anthropic Managed Agents, OpenAI Agents SDK, AgentCore Gateway/Registry, SAP BTP/Cloud ALM, CMDB, NHI, SBOM, legal hold) were **not researched** in this session: status UNVERIFIED / OPEN."]
(R / "SOURCE_REGISTER.md").write_text("\n".join(md), encoding="utf8")

# ---------------- claim traceability
T = [
 ("C01", "Agents need owner, lifecycle state and transition criteria", "VENDOR_DOCUMENTED", "R01;R02", "ADR-002 four dimensions", "Every transition has roles+gates; undefined/unauthorized rejected", "domain.AGENT_SM; lifecycle.transition", "tests/test_acceptance_a.py::test_unapproved_transition_rejected;tests/test_acceptance_a.py::test_production_requires_all_validation_gates"),
 ("C02", "Emergency suspension is distinct from retirement", "VENDOR_DOCUMENTED", "R02", "ADR-002", "suspended flag orthogonal to lifecycle_state", "lifecycle.suspend", "tests/test_acceptance_a.py::test_emergency_suspension_is_not_retirement"),
 ("C03", "Agent-level actions do not imply shared component/connected-service revocation", "VENDOR_DOCUMENTED", "R05", "ADR-003/006", "Shared components RETAIN/DETACH_AGENT; grant revocation explicit", "retire.disposition_for; step D11", "tests/test_acceptance_a.py::test_shared_component_deletion_blocked_while_consumers_remain;tests/test_acceptance_a.py::test_survivors_and_external_consumers_continue"),
 ("C04", "Version-specific removal is a distinct scope", "VENDOR_DOCUMENTED", "R17", "ADR-003", "VERSION/DEPLOYMENT retirement scopes", "retire.scope_of", "tests/test_acceptance_a.py::test_retiring_one_deployment_leaves_unaffected_versions"),
 ("C05", "Deletion completes asynchronously and may fail; intent differs from observed completion", "VENDOR_DOCUMENTED", "R17", "ADR-008", "INTENT/DONE/FAILED persisted steps; verify_state", "retire.run; runtime.verify_state", "tests/test_acceptance_b.py::test_process_restart_does_not_lose_retirement_state;tests/test_acceptance_b.py::test_failure_persists_steps_and_resumes_irreversible_not_rolled_back"),
 ("C06", "Decommissioning should not leave dangling permissions or undocumented dependencies", "VENDOR_DOCUMENTED", "R02", "ADR-005/010", "Grant revocation + D15 probes of every path + dependency reconciliation", "retire step D03/D11/D15", "tests/test_acceptance_a.py::test_target_rejected_on_every_path_after_retirement;tests/test_live_stack.py::test_full_retirement_of_a001_on_real_processes"),
 ("C07", "Emergency termination revokes permissions and halts operations", "VENDOR_DOCUMENTED", "R02", "ADR-010", "revoke_grant + token revocation honoured at MCP", "enforce.revoke_grant", "tests/test_live_stack.py::test_mcp_rejects_revoked_credential_even_with_established_signature"),
 ("C08", "Decommissioning must consider legal/regulatory retention; avoid indiscriminate deletion", "STANDARD_DOCUMENTED", "R04", "ADR-008", "Legal hold blocks disposal; archive copy; purge separate", "retire step D13; purge_archive", "tests/test_acceptance_a.py::test_legal_hold_prevents_artifact_disposal;tests/test_acceptance_b.py::test_purge_is_separate_and_only_on_isolated_synthetic_fixture"),
 ("C09", "Versioning enables rollback and audit of agent logic", "VENDOR_DOCUMENTED", "R10", "ADR-002", "agent_version/prompt_version objects", "seed.seed", "tests/test_acceptance_a.py::test_versions_and_deployments_have_independent_state"),
 ("C10", "Workflows vs model-driven agents differ; do not misrepresent", "VENDOR_DOCUMENTED", "R14", "ADR-007", "Deterministic adapters; FIXTURE_MODEL labelled SYNTHETIC_FIXTURE; LIVE_MODEL denied", "runtime.execute_workload", "tests/test_acceptance_b.py::test_fixture_and_live_execution_are_distinguished"),
 ("C11", "Delegation chains and cached credentials enable privilege abuse", "FRAMEWORK_DERIVED", "R16", "ADR-010", "Per-agent identities, delegated tokens, cached-token probe", "enforce.authorize; replay_token", "tests/test_acceptance_a.py::test_target_rejected_on_every_path_after_retirement"),
 ("C12", "Tool misuse via injection must not trigger destructive actions", "FRAMEWORK_DERIVED", "R15", "ADR-007", "Destructive operations are not tools; allowlist; server-side RBAC", "runtime.execute_workload; mcp_server", "tests/test_acceptance_b.py::test_prompt_injection_cannot_trigger_destructive_actions"),
 ("C13", "Registry record, desired and observed runtime state are separate", "PROJECT_DECISION", "R06", "ADR-004", "consistency.detect", "consistency.py", "tests/test_acceptance_a.py::test_registry_runtime_inconsistency_detected"),
 ("C14", "Zero known consumers does not prove zero actual consumers", "ENGINEERING_INFERENCE", "-", "ADR-005/006", "Completeness is scoped; observed-only deps => UNKNOWN; brownout reopens", "depgraph.completeness; step D09", "tests/test_acceptance_a.py::test_unknown_dependency_blocks_destructive_operation;tests/test_acceptance_b.py::test_brownout_unexpected_consumer_reopens_assessment"),
 ("C15", "Approvals bind to plan hash, scope, policy and expire; stale plans are refused", "PROJECT_DECISION", "-", "ADR-009", "fingerprint + approval objects", "retire.approve/run", "tests/test_acceptance_b.py::test_dependency_change_invalidates_plan;tests/test_acceptance_b.py::test_stale_and_replayed_approvals_rejected"),
 ("C16", "No model/executor may certify its own closure", "PROJECT_DECISION", "R02", "ADR-011", "close() requires INDEPENDENT_VALIDATOR != executor; criteria with evidence", "retire.close", "tests/test_acceptance_b.py::test_closure_requires_evidence_for_every_criterion_and_verification"),
 ("C17", "Evidence export is tamper-evident (not immutable, not non-repudiation)", "ENGINEERING_INFERENCE", "-", "ADR-011", "Hash chain + manifest + standalone verifier", "evidence.py; scripts/verify_evidence.py", "tests/test_acceptance_b.py::test_digests_detect_modified_exported_artifacts;tests/test_acceptance_b.py::test_evidence_export_contains_no_secrets"),
 ("C18", "MCP server stateless streamable-http; each request carries credentials", "STANDARD_DOCUMENTED", "A01", "ADR-014", "FastMCP stateless_http with per-request bearer authorization", "mcp_server.py", "tests/test_live_stack.py::test_all_workloads_execute_via_real_worker_http_and_mcp"),
 ("C19", "MCP authorization spec is OAuth-based; ALDW tokens are a local simplification", "STANDARD_DOCUMENTED", "A02", "ADR-010", "Documented limitation; not claimed as MCP-spec-compliant auth", "enforce.py", "(limitation - no test; see docs/governance/FINDINGS_REGISTER.csv IR-03)"),
 ("C21", "Shared platform credentials survive agent retirement; dedicated platform principals are revoked with the agent", "VENDOR_DOCUMENTED", "R05;R02", "ADR-003/006", "Layered credentials; DETACH_AGENT vs REVOKE_AGENT_GRANT", "retire.build_plan; step D11", "tests/test_estate.py::test_footprint_separates_dedicated_from_shared_and_agent_retirement_never_disposes_shared;tests/test_estate.py::test_platform_technology_scenarios_pass"),
 ("C22", "Last known consumer of a shared component triggers a separate component review, never auto-deletion", "ENGINEERING_INFERENCE", "R04;R02", "ADR-006", "REVIEW_FOR_RETIREMENT + candidate + COMPONENT scope", "retire.build_plan; close D18", "tests/test_estate.py::test_platform_technology_scenarios_pass"),
 ("C23", "Orchestrator reads through typed tools and refuses writes (AI proposes, human approves)", "ENGINEERING_INFERENCE", "R14;R15", "ADR-007", "Typed READ-only tool registry; deterministic planner", "aldw/advisor.py", "tests/test_estate.py::test_advisor_is_deterministic_read_only_and_refuses_writes"),
 ("C24", "Retired agent's dependency evidence is retained (ended, not deleted)", "STANDARD_DOCUMENTED", "R04", "ADR-008", "Edges ENDED with ended_by; restore re-activates", "retire D14", "tests/test_estate.py::test_dependency_edges_are_ended_not_deleted_and_restore_reactivates_them"),
 ("C20", "Public showcase must not depend on Community Cloud persistence", "PROJECT_DECISION", "A04", "ADR-012/013", "Replay-only bundle, no DB/API/workers", "showcase/", "tests/test_acceptance_b.py::test_no_external_system_access_or_cloud_credentials_in_code"),
]
with open(R / "CLAIM_TRACEABILITY.csv", "w", newline="", encoding="utf8") as fh:
    w = csv.writer(fh); w.writerow(["claim_id", "claim", "classification", "source_ids", "architecture_decision", "control", "implementation", "tests"]); w.writerows(T)

L = [
 ("L01", "Agent retirement must not be equated with deleting shared components", "SPEC_DERIVED_THEME", "Master prompt s1/s5 (AP05)", "ADR-003/006; AC13; C03"),
 ("L02", "Agent/deployment/component lifecycles are decoupled", "SPEC_DERIVED_THEME", "Master prompt AP03", "ADR-002; four dimensions"),
 ("L03", "Dependencies (incl. unknown/external consumers) govern retirement safety", "SPEC_DERIVED_THEME", "Master prompt s7", "AC14/AC17; completeness"),
 ("L04", "Business-process accountability is distinct from technical execution", "SPEC_DERIVED_THEME", "Owner baseline s6", "Roles + obligations + closure"),
 ("L05", "Retirement needs evidence-based verification, not command success", "SPEC_DERIVED_THEME", "Master prompt D15-D17", "D15/D16/close(); AC37/38"),
]
L_IDENTITY = [('L06', 'Human process owner leaves or changes role: agent ownership is reassigned and access recertified, without automatic retirement', 'STAKEHOLDER_QUESTION (relayed by owner, not a verbatim thread)', 'Owner request 2026-12-02, scenario item 1', 'aldw/identity.py owner_event/reassign_owner/recertify; Operate > Identity & permissions; scenario cross_platform_identity_lifecycle; tests ALDW-X14', 'COVERED_LOCAL_SANDBOX: synthetic ledger; HR/IAM trigger is a DEMO action, no HR or Entra connection'), ('L07', 'Retirement revokes agent-specific SAP authorizations, Microsoft Entra permissions, delegated access, credentials and MCP tool permissions', 'STAKEHOLDER_QUESTION (relayed by owner, not a verbatim thread)', 'Owner request 2026-12-02, scenario item 2', 'retire D11 + identity.revoke_for_retirement; D15 probes; tests ALDW-X15', 'COVERED_LOCAL_SANDBOX: revocation is SIMULATED in a synthetic ledger (SIMULATED_REVOCATION); no live SAP system or Microsoft tenant was called'), ('L08', 'Shared identity protection: preserve permissions required by surviving consumers', 'STAKEHOLDER_QUESTION (relayed by owner, not a verbatim thread)', 'Owner request 2026-12-02, scenario item 3', 'shared entitlements detached never revoked; closure C11; last consumer flagged not deleted; tests ALDW-X16', 'COVERED_LOCAL_SANDBOX'), ('L09', 'Orphaned permissions: detect residual access after retirement and block closure until resolved', 'STAKEHOLDER_QUESTION (relayed by owner, not a verbatim thread)', 'Owner request 2026-12-02, scenario item 4', 'identity.scan_residual + closure C10; resolve_orphan (security reviewer, revoke only); tests ALDW-X17', 'COVERED_LOCAL_SANDBOX: detection covers the synthetic inventory plus a SIMULATED tenant-scan finding; a real tenant scan adapter is not built'), ('L10', 'Verified closure: rejected post-revocation access attempts, audit evidence and joint IT-business sign-off', 'STAKEHOLDER_QUESTION (relayed by owner, not a verbatim thread)', 'Owner request 2026-12-02, scenario item 5', 'D15 entitlement probes; hash-chained evidence events; identity.require_signoff/sign + closure C12 + independent validator; tests ALDW-X18', 'COVERED_LOCAL_SANDBOX: joint sign-off is opt-in per retirement (not mandatory for every retirement); approvals are DEMO_APPROVAL')]   # added 2026-12-02 (identity lifecycle scenario)
with open(R / "LINKEDIN_COVERAGE_MATRIX.csv", "w", newline="", encoding="utf8") as fh:
    w = csv.writer(fh); w.writerow(["theme_id", "theme", "provenance", "derived_from", "aldw_coverage", "verbatim_comment_available", "status"])
    for t in L: w.writerow(list(t) + ["NO", "EVIDENCE_GAP: original LinkedIn thread not available; themes are reconstructed from the spec, NOT verbatim source content"])
    for n in L_IDENTITY: w.writerow([n[0], n[1], n[2], n[3], n[4], "NO", n[5]])

# ---------------- findings register
MISSING_REVIEW = "SOURCE_MISSING: ALDW v0.1 Independent Architecture Review PDF not present in workspace; finding text unavailable - not invented"
SRC_REVIEW = "docs/reviews/source/ALDW_v0.1_Independent_Architecture_Review.pdf"
SRC_DIR = "docs/reviews/source/GPT_revalidation_directive.pdf"
MISSING_DIR = "SOURCE_MISSING: GPT revalidation directive (F25-F38 / AC54-AC67) not provided; finding text unavailable - not invented"
F = []
known = {"F01": ("Scope/effort of full implementation", "Resolved by owner acceptance of full scope (D1) - not by scope reduction", "OWNER_DECISION D1; full gates G0-G7 executed locally", "OWNER_DECISION"),
         "F15": ("Workloads must be model-capable", "Three model-capable workloads; live inference DEFERRED", "runtime.execute_workload modes DETERMINISTIC/FIXTURE_MODEL/LIVE_MODEL(denied); tests AC40", "PARTIAL: LIVE model qualification DEFERRED_NOT_AUTHORIZED"),
         "F16": ("Actual MCP protocol implementation", "Official MCP SDK server + client, tool-level enforcement", "aldw/mcp_server.py; tests/test_live_stack.py (4 tests PASS)", "CLOSED_LOCAL"),
         "F19": ("Public showcase approach", "Replay-only bundle prepared; publication NOT performed (separate approval)", "showcase/ + scripts/build_replay.py", "PARTIAL: publication gated")}
for i in range(1, 39):
    fid = f"F{i:02d}"
    if fid in known:
        t, res, ev, st = known[fid]
        F.append([fid, t, "Owner baseline s5", res, ev, st])
    elif i >= 25:
        F.append([fid, "(text unavailable)", "GPT revalidation directive", MISSING_DIR, "none", "OPEN_SOURCE_MISSING"])
    else:
        F.append([fid, "(text unavailable)", "v0.1 Independent Review PDF", MISSING_REVIEW, "none", "OPEN_SOURCE_MISSING"])
IR = [
 ("IR-01", "Scenario laboratory uses in-process simulated workers (not MCP protocol)", "ALDW own review", "Labelled INPROC in every result; real-process evidence is in tests/test_live_stack.py and scripts/e2e_api.py", "tests/test_acceptance_b.py::test_scenario_laboratory_all_scenarios_pass", "ACCEPTED_LIMITATION"),
 ("IR-02", "Evidence chain is tamper-evident only; SQLite file editable; no actor non-repudiation", "ALDW own review", "Documented; standalone verifier; head-pinning advice", "AC36", "ACCEPTED_LIMITATION"),
 ("IR-03", "Tokens are local HMAC demo tokens, not OAuth/IdP; not MCP-spec authorization", "ALDW own review", "Documented in ADR-010; production would need IdP + RFC 8707/9728", "-", "OPEN_FUTURE"),
 ("IR-04", "Persona API keys are demo identities; DEMO_APPROVAL labels everywhere", "ALDW own review", "No HUMAN_APPROVAL evidence exists", "AC40", "ACCEPTED_LIMITATION"),
 ("IR-05", "Zero-known-consumers fallacy", "ALDW own review", "Scoped completeness, observed-only => UNKNOWN, brownout", "AC14/X01", "CLOSED_LOCAL"),
 ("IR-06", "Business calendar simulated; no real observation window", "ALDW own review", "Labelled SIMULATED; policy close window", "X04", "ACCEPTED_LIMITATION"),
 ("IR-07", "SQLite single-node; concurrency by BEGIN IMMEDIATE + resource locks + lease; not distributed", "ALDW own review", "Documented; no distributed atomicity claimed", "AC25", "ACCEPTED_LIMITATION"),
 ("IR-08", "Research coverage incomplete (ISO, SAP, OTel, Streamlit docs unreadable; additional topics not researched)", "ALDW own review", "SOURCE_REGISTER access limitations", "-", "OPEN_RESEARCH"),
 ("IR-10", "Platforms (SAP, Salesforce, AI Foundation, AWS, GCP) are MODELLED; no tenant behaviour or vendor API was verified", "ALDW own review", "UI labels MODELLED / 'Live interfaces reached: 0'; adapters disabled", "tests/test_acceptance_b.py::test_no_external_system_access_or_cloud_credentials_in_code", "ACCEPTED_LIMITATION"),
 ("IR-11", "Advisor is a deterministic keyword planner, not an LLM; unrecognised questions fall back to an estate overview", "ALDW own review", "Documented; LLM planner DEFERRED_NOT_AUTHORIZED; same tool contract", "tests/test_estate.py::test_advisor_is_deterministic_read_only_and_refuses_writes", "ACCEPTED_LIMITATION"),
 ("IR-12", "UX review was performed by the implementer, not an independent UX specialist; no user testing", "ALDW own review", "docs/reviews/UX_EXPERT_REVIEW.md discloses this", "-", "OPEN_REVIEW"),
 ("IR-09", "Reference app (finance-reconciliation-agent.streamlit.app) rendered only a loading spinner when fetched; no visual parity claimed", "ALDW own review", "Neutral enterprise theme used", "-", "ACCEPTED_LIMITATION"),
]
for r in IR: F.append([r[0], r[1], r[2], r[3], r[4], r[5]])
for r in F:                                   # explicit source state + the path where the missing source is expected (never invented content)
    miss = r[1] == "(text unavailable)"
    r += ["SOURCE_MISSING" if miss else "ESTABLISHED", (SRC_DIR if r[2].startswith("GPT") else SRC_REVIEW) if miss else ""]
with open(G / "FINDINGS_REGISTER.csv", "w", newline="", encoding="utf8") as fh:
    w = csv.writer(fh); w.writerow(["finding_id", "title", "origin", "resolution / design decision", "implementation or test evidence", "status", "source_state", "expected_source_path"]); w.writerows(F)
md = ["# Findings register (F01-F38 + implementation review IR-xx)", "",
      "**Honesty note:** the original v0.1 review PDF and the GPT revalidation directive (F25-F38, AC54-AC67) were not available in the workspace. Their finding text is NOT reconstructed; those rows stay `OPEN_SOURCE_MISSING`. No finding is closed without evidence or an approved deferral.", "",
      "| ID | Title | Origin | Resolution / decision | Evidence | Status | Source state | Expected source path |", "|---|---|---|---|---|---|---|---|"]
md += [f"| {' | '.join(str(c).replace('|', '/') for c in r)} |" for r in F]
(G / "FINDINGS_REGISTER.md").write_text("\n".join(md), encoding="utf8")
print("research/governance registers written:", len(rows), len(T), len(F))

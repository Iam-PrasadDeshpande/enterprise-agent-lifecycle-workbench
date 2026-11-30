# Research baseline

**Method.** `scripts/research_fetch.py` retrieved each listed URL (public HTTP GET), recording status, title, SHA-256 prefix, retrieval timestamp and keyword hits (`FETCH_LOG.csv`). Findings in `SOURCE_REGISTER.md` are limited to text present in those extracts. Sources behind JavaScript rendering or anti-bot challenges were **not** read and are marked `ACCESS_LIMITED`.

## What the sources support (verified page text)
1. **Lifecycle ownership and stages** – AWS AGENTOPS03/-BP01: documented owner, lifecycle states with transition criteria, registry as input to decommissioning dependency analysis, emergency termination, clean decommissioning (R01, R02). → `VENDOR_DOCUMENTED`.
2. **Safe decommissioning is not deletion** – NIST GOVERN 1.7: avoid irregular/indiscriminate termination; legal/security investigations may need artifacts (R04). → `STANDARD_DOCUMENTED`.
3. **Agent-level action ≠ connected-service/shared-component action** – Microsoft agent actions (R05).
4. **Version-scoped deletion with asynchronous status and failure state** – AWS DeleteAgentRuntime (R17).
5. **Workflow vs agent** – Anthropic (R14); informs the deterministic/model-driven separation.
6. **Identity/privilege abuse via delegation and cached credentials** – OWASP ASI03 (R16).

## What is NOT established
* ISO/IEC 5338 and 42001 text (R12/R13) – unread; no alignment or compliance statement is made.
* SAP Joule Studio undeployment (R08), OpenTelemetry GenAI conventions (A03), Streamlit Community Cloud persistence (A04) – unread/404.
* Additional research topics named in the master prompt (Foundry, ADK, Managed Agents, OpenAI Agents SDK, AgentCore Gateway/Registry, SAP BTP/Cloud ALM, CMDB, NHI, SBOM, legal-hold practice) – **not researched** this session.
* Google R06/R07 and OpenAI R09, Canada R11 were only partially analysed.

## Classification discipline
Each material requirement in `CLAIM_TRACEABILITY.csv` carries one of VENDOR_DOCUMENTED / STANDARD_DOCUMENTED / FRAMEWORK_DERIVED / ENGINEERING_INFERENCE / PROJECT_DECISION / UNVERIFIED and maps to tests. ALDW's exact mechanisms (plan hash binding, brownout, D01–D18, closure criteria) are **PROJECT_DECISION / ENGINEERING_INFERENCE**, not industry requirements.

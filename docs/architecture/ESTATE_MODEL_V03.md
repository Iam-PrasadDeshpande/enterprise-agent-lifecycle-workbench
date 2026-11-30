# ALDW v0.3 — multi-platform estate and retirement semantics

> PROJECT_DECISION / synthetic model. No real SAP, Salesforce, AWS, GCP or AI Foundation tenant is connected; platform behaviour is **modelled, not tenant-verified**.

## Why v0.3
Agent retirement must be reasoned about **per technology** and **per platform dependency**: an agent owns some components, shares others across agents and platforms, and may call (or be called by) agents on other platforms. v0.3 models that explicitly and lets users walk the retirement lifecycle themselves.

## Estate (15 agents, 5 technology profiles, 5 platforms)
| Profile | Agents | Platforms | Shared (retained) | Dedicated (retired with agent) |
|---|---|---|---|---|
| SAP-specific | A001 Accrual, A002 GR/IR, A003 AP exception, A004 Requisition triage, A005 Sales-order exception | SAP | SAP credential, SAP host, S/4 data service | runtime, MCP identity+grant, prompt, memory, artifacts, registry record |
| Salesforce-specific | A006 Lead qualification, A007 Case triage, A008 Renewal risk | Salesforce | Salesforce credential, Agentforce host, CRM org | + Agentforce topic (disabled) |
| Custom on AI Foundation | A009 Policy Q&A, A010 Contract review, A011 Master-data steward | AI Foundation | AIF credential, host, model gateway, knowledge index | + vector index (archived) / MDM cache |
| Hybrid SAP + AWS | A012 Order-to-cash, A013 Cloud-cost allocation | SAP **and** AWS | SAP **and** AWS credentials, hosts, S3 store | + S3 bucket (archived), SAP tech-user / AWS role (revoked) |
| Hybrid SAP + GCP | A014 Demand forecast, A015 Invoice Document AI | SAP **and** GCP | SAP **and** GCP credentials, Vertex platform | + Vertex endpoint / Document-AI processor (disabled), GCP service account (revoked) |

Cross-platform agent-to-agent calls: A003→A002, A012→A002 (AWS hybrid → SAP), A014→A004 (GCP hybrid → SAP), A015→A003 (GCP hybrid → SAP), A011→A009 (same platform). Everywhere else: shared MCP gateway, model provider, scheduler, queue, observability, gateway; external consumers EXT-DASH and EXT-CLOSE (period close, reads A001's retained artifact).

## Credential layering (the key distinction)
1. **Platform credential** (e.g. `COMP-CRED-SAP`) — **shared**, declared SHARED by its owner, *never* revoked by an agent retirement.
2. **Agent's dedicated platform principal** (SAP tech-user, AWS role, GCP service account) — **dedicated**, revoked with the agent (D11) while the platform credential stays.
3. **Agent MCP identity + grant** — **dedicated**, revoked with the agent.

## Retirement semantics added/clarified
* **Agent ≠ component.** `build_plan` assigns `DETACH_AGENT` (shared, others remain), `REVIEW_FOR_RETIREMENT` (shared, this agent is the **last known consumer** — flagged, *not deleted*), `DISABLE`/`ARCHIVE`/`REVOKE_AGENT_GRANT` (dedicated).
* **Last-consumer rule.** Zero known consumers does not prove zero actual consumers: the shared component becomes a *candidate*; its own component retirement (owner + security approvals, completeness, verification, validator closure) is a separate workflow (`COMPONENT` scope).
* **Edges are ended, not deleted** (D14): the agent's dependency edges become `ENDED` with `ended_by`; history stays; shared components stop counting it. Restore re-activates them.
* **Peer effects.** Retiring a callee degrades its callers' peer call visibly (`a2a_peer: DEGRADED`); business output is unchanged and the effect is recorded as evidence (`peer_effects`).
* **Dedicated platform principals** are revoked in D11 alongside the agent's grant.
* **Read-only what-if** (`/impact/{scope}/{target}`) builds the plan without creating a retirement or changing state.
* **Development cycle:** register (AGENT_OWNER) → PROPOSED → gates → PILOT/PRODUCTION → deploy (EXEC_OPERATOR) → run → retire, all through the same service layer.

## Governance advisor (orchestrator pattern)
Question → deterministic intent routing → plan of **typed READ tools** (`estate.footprint`, `impact.preview`, `platform.agents`, `component.consumers`, `estate.last_consumers`, `scenario.catalog`, `estate.list_agents`) → trace → answer. No write tool exists; write intents return the read-only impact plus a pointer to the governed journey. A live LLM planner is **DEFERRED_NOT_AUTHORIZED** and would plug in behind the same tool contract.

## UI structure (v0.3)
Sidebar: **Start** (My Home) · **Retirement journey** (1 Understand footprint · 2 Plan & approve · 3 Execute · 4 Verify & reconcile · 5 Close & follow up) · **Build** (Agent lifecycle) · **Operate** (run, simulate, dependencies, assurance) · **Architecture** (Live run replay · Complete architecture) · **Reference** (research). Global context: scenario, guided mode, technical details, persona. See `docs/reviews/UX_EXPERT_REVIEW.md`.

# Cross-platform identity lifecycle and orphaned permissions (v0.3.1 addition)

Answers the stakeholder question: *what happens to an agent's access when its human owner leaves, and how do we prove nothing is left behind after retirement?*

## Simulated, not live (read first)
Everything below runs against a **synthetic SAP + Microsoft Entra ledger** held in the local sandbox store (`entitlement`, `person`, `owner_assignment`, `recert`, `signoff` objects).
* No SAP system, Microsoft tenant, directory, HR system or Graph/SAP authorization API is contacted. No credential values are stored (the ledger tracks existence and state only).
* A "revocation" flips a ledger record and revokes the linked MCP/platform grant; it is labelled `SIMULATED_REVOCATION` in the step result, the API (`execution`) and the UI. Evidence class stays `EXECUTED_LOCAL_SANDBOX`; **no `LIVE_*` evidence exists**.
* "Access attempts" after revocation are attempts against that ledger (and, for MCP, the real in-process enforcement layer). A live platform adapter would be a separate, separately authorized build.
* The HR/IAM trigger ("owner leaves") is a DEMO action by the business-owner persona. Approvals and sign-offs are `DEMO_APPROVAL`.

## What already existed and was reused (unchanged)
Retirement workflow D01–D18, plan hash + approvals, MCP grant and dedicated platform-principal revocation (D11), shared-credential retention and last-consumer REVIEW_FOR_RETIREMENT, D15 rejected-access probes, D16 survivor regression, independent-validator closure, hash-chained evidence, DEMO personas and server-side role checks, scenario laboratory and replay.

## What was added (`aldw/identity.py`)
| Capability | Mechanism |
|---|---|
| Entitlement inventory per agent: `MCP_TOOL_GRANT`, `SAP_ROLE`, `SAP_TECH_USER`, `ENTRA_SERVICE_PRINCIPAL`, `ENTRA_CLIENT_SECRET`, `ENTRA_DELEGATED_CONSENT`, platform principals; shared `SAP_COMM_USER`, `ENTRA_APP_ROLE`, `ENTRA_GROUP` | seeded by `estate.provision_agent` (also for newly registered agents) |
| Accountable-owner register + owner leaver/mover | `owner_event` (LEFT / ROLE_CHANGED): ownership becomes `OWNER_UNAVAILABLE`, recertification opens, delegated access made on the leaver's behalf is flagged. **Agent is not retired or suspended.** |
| Reassignment + recertification | `reassign_owner` (business owner) then `recertify` (security reviewer): every active entitlement needs KEEP / REVOKE / REISSUE; a departed owner's delegation cannot be KEPT (`DELEGATION_NOT_KEPT`) |
| Revocation at retirement | D11 calls `revoke_for_retirement`: agent-specific declared entitlements revoked, shared ones **detached, never revoked**; a shared identity left without consumers is kept and flagged `LAST_CONSUMER_REVIEW_FOR_RETIREMENT` |
| Plan visibility | `plan.identity_effects` (read-only preview of REVOKE / RETAIN per entitlement) for approvers |
| Rejected post-revocation attempts | D15 adds one probe per revoked entitlement (`SAP_NOT_AUTHORIZED`, `ENTRA_ACCESS_REJECTED`, `GRANT_REVOKED`); Stage 4 shows the count per platform |
| Orphaned permissions | `scan_residual` finds ACTIVE access for the retired agent, including **undeclared** access (never silently revoked). Closure criterion **C10** blocks closure; only the security reviewer can resolve it and only by revoking (`RESOLUTION_NOT_ALLOWED` for any accept-the-risk path) |
| Shared identity protection | Closure criterion **C11**: shared identities still usable by surviving consumers |
| Joint IT–business sign-off | `require_signoff` (opt-in per retirement) then `sign(BUSINESS)` by BUSINESS_OWNER and `sign(IT)` by SECURITY_REVIEWER, only on VERIFYING evidence; closure criterion **C12**; the independent validator still closes |

Design choices to know: the sign-off is **opt-in per retirement** so existing retirements and tests are unchanged; the owner register is separate from the agent record (the agent's `business_owner` is updated on reassignment, which also invalidates any approved-but-unexecuted plan through the existing fingerprint); undeclared access exists only when simulated (`inject_residual`) — the seeded estate has none.

## API
`GET /identity/ledger/{agent}` · `GET /identity/owners` · `POST /identity/owner-event` · `/identity/reassign` · `/identity/recertify` · `/identity/simulate-residual` · `/identity/resolve-orphan` · `GET|POST /identity/signoff/{rid}` (+ `/require`) · `POST /identity/attempt/{entitlement}`. Roles are enforced server-side (403 on the wrong persona).

## Exact demo navigation path
**A. One-click, recorded (≈1 minute):** sidebar **Operate** → tab **Hands-on simulations** → group **Identity & access** → simulation *cross platform identity lifecycle* → **Run simulation**. Read the 39-row check table, then the **Before / after permission views** panel (choose view 1 on the left, view 4 on the right). Optional: **Open this run in Live run →** to replay the evidence timeline.

**B. Hands-on, guided mode on (≈5 minutes), one browser session (sandbox state lives in the session):**
1. Sidebar **Scenario → H · Cross-platform identity lifecycle** (focus agent A012).
2. **Operate → Identity & permissions**: *Owner leaves* → note "Retirement triggered: False", agent still `PRODUCTION`; pick *New owner* = Deputy Finance Controller → **Reassign ownership** → **Recertify access** (delegation re-issued for the new owner).
3. Same tab: **Simulate undeclared access (tenant drift)** → the view shows `1 undeclared`.
4. **Retirement journey 1 → 2 → 3**: Start retirement of A012, generate plan (check the identity effects), dry run, approve, Stage 3 *Auto-play to verification*.
5. **Stage 4**: "Entitlement access attempts … rejected across ENTRA, MCP, SAP" plus the probe table.
6. **Operate → Identity & permissions**: red banner "closure is blocked (criterion C10)"; **Require joint IT + business sign-off** → *Business sign-off* → *IT sign-off*.
7. **Stage 5 → Close retirement as independent validator** → refused (`CLOSURE_CRITERIA_UNMET — C10`). Back on Identity & permissions → **Revoke ENT-A012-SHADOW**. Stage 5 → close again → **Closure ACCEPTED**.
8. Identity tab: *Attempt access* → `REJECTED`; the after-view shows agent-specific entitlements REVOKED and shared ones DETACHED (still ACTIVE for other agents).

## Not covered / limits
No live SAP, Entra, Graph or HR connection; no real tenant scan (drift is simulated); sign-off not mandatory for every retirement; Microsoft Entra is modelled as an identity provider alongside the five platforms (not a sixth hosted-agent platform); AWS/GCP principals appear only as generic platform principals; the replay showcase bundle (`showcase/replay/replay.json`) was **not** rebuilt with the new scenario; independent G6 acceptance of this addition is not done.

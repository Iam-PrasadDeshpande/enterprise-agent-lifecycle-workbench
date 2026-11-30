# Retirement runbook (local sandbox; DEMO personas)

Every step is performed through the control-plane API/UI under the persona shown. Evidence for each step lands in the hash-chained event log.

| # | Action | Persona (authority) | Prerequisite | Expected effect | Observed via |
|---|---|---|---|---|---|
| 1 | `POST /retirements` (scope AGENT/VERSION/DEPLOYMENT/CAPABILITY/COMPONENT) | BUSINESS_OWNER / AGENT_OWNER / COMPONENT_OWNER / EXEC_OPERATOR | target exists | REQUESTED; no runtime change | retirement state |
| 2 | Acknowledge each outside consumer (`/consumers/ack`) | BUSINESS_OWNER / AGENT_OWNER / COMPONENT_OWNER | consumer arrangement exists (manual SOP, migration) | consumer ACKNOWLEDGED | plan blockers clear |
| 3 | `assess` | EXEC_OPERATOR | — | versioned plan: scope, dispositions, upstream/downstream, completeness, blockers, approvals required, residual risks | plan JSON |
| 4 | `dry-run` | any | plan exists | **0 mutations** (verified by object-version snapshot) | `mutations: 0` |
| 5 | `approve` ×N | roles required by risk (HIGH: BUSINESS_OWNER + SECURITY_REVIEWER + CHANGE_APPROVER) | no blockers | approvals bound to plan hash/scope/policy; TTL | `APPROVED` |
| 6 | `run` | EXEC_OPERATOR | APPROVED, plan fresh, not in close window | D01–D14; locks taken; D08 closes admission; D09 **waits** for brownout | step table |
| 7 | Advance simulated clock past brownout | EXEC_OPERATOR / BUSINESS_OWNER | — | D09 completes (unexpected brownout caller ⇒ assessment reopened, admission restored) | `/clock/advance` |
| 8 | Resolve pending finance obligations | BUSINESS_OWNER | — | D10 can pass | obligation status |
| 9 | `run` again | EXEC_OPERATOR | — | D11 revoke (irreversible), D12 stop/remove, D13 archive, D14 registry; then D15/D16 verification → `VERIFYING` | D15 probe table, D16 digests |
| 10 | `close` | INDEPENDENT_VALIDATOR ≠ executor | VERIFYING | closure criteria C1–C9 with evidence; agent `RETIRED`; D18 candidates | closure evidence |

## Blocked-path quick reference
| Code | Meaning | Action |
|---|---|---|
| `SHARED_COMPONENT_HAS_CONSUMERS` | shared component cannot be retired | retire consumers first; separate component workflow |
| `A2A_CONSUMER_ACTIVE` / `CONSUMER_UNACKNOWLEDGED` | another agent/app depends on target | owner acknowledges migration or retire consumer first |
| `DEPENDENCY_COMPLETENESS_UNKNOWN/STALE/CONFLICTING` | scoped evidence insufficient | resolve undeclared/observed-only dependencies; reconcile |
| `UNKNOWN_DEPENDENCY` | affected dedicated component has unknown dependency | owner assigns/removes dependency |
| `PLAN_STALE` | evidence changed since approval | re-assess; re-approve |
| `PERIOD_CLOSE_WINDOW` | simulated date within close window | wait / change policy via governance |
| `LEGAL_HOLD` | disposal prohibited | retain; archive copy only |
| `OBLIGATIONS_OPEN` (wait) | pending finance items | business owner resolves |

Irreversible steps: D11 (grant revocation) and D12 (runtime removal). They are never reported as rolled back; see the recovery runbook.

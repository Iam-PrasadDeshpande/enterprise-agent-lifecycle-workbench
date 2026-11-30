# Enterprise Agent Lifecycle Reference Model v0.2 (project reference model)

> PROJECT_DECISION. This is **not** an industry-certified or ISO-aligned standard. Source-backed directions are cited in `docs/research/SOURCE_REGISTER.md`; the exact mechanisms below are project engineering choices.

## Three governance levels
1. **Enterprise governance** – roles, risk-based approval policy, evidence, closure authority.
2. **Platform governance & execution** – registry, gateway, workers, shared MCP, adapters, dependency graph.
3. **Business-process accountability** – capability owner, replacement/continuity arrangement, finance obligations.

## Governed object types (all implemented as versioned objects in `aldw/store.py`)
Business capability · Business process · Logical agent · Agent version · Deployment · Component · Identity (+ grant, token) · Registry record · Consumer relationship · Dependency evidence · Retirement workflow · Approval · Business outcome (workload result) · Manual intervention (consumer acknowledgement / obligation resolution) · Commercial/financial obligation · Closure evidence.

## Principles (AP01–AP16 from the master prompt, with implementation)
| AP | Principle | Where it lives |
|---|---|---|
| AP01 | Extend SDLC, don't invent a parallel method | Persistent states + gates mirror dev→pilot→prod; retirement is a change workflow |
| AP02 | Business intent drives the logical agent lifecycle | `capability.replacement_capability` required for AGENT retirement |
| AP03 | Decouple agent, deployment, component lifecycles | Separate state machines and retirement scopes |
| AP04/AP10 | Continuously reconciled dependencies; unknown blocks destruction | `depgraph.reconcile/completeness`, `UNKNOWN_DEPENDENCY` |
| AP05 | Shared components protected from implicit retirement | `disposition_for`: SHARED/EXTERNAL → RETAIN; COMPONENT scope blocked while consumers |
| AP06 | Declared ≠ actual runtime state | registry vs `desired_state` vs `observed_state`; `consistency.detect` |
| AP07 | Least privilege at execution boundaries | per-agent grants; checks at gateway, worker, queue, MCP |
| AP08 | Business continuity & transaction integrity | obligations (D10), completed effects digest (C7) |
| AP09 | Evidence-driven, independently verifiable | closure by `INDEPENDENT_VALIDATOR`, hash-chained events |
| AP11 | Provider-independent governance, provider-specific adapters | `LocalSandboxAdapter` + capability matrix; external adapters DISABLED |
| AP12 | LLM cannot bypass governance | destructive ops are not tools; allowlist; RBAC server-side |
| AP13 | Suspension ≠ retirement | `suspended` flag; AC05 |
| AP14 | Design includes eventual retirement | `retirement_policy` attribute; plan templates |
| AP15 | Independent component ownership | component retirement is its own scope/approval; D18 creates candidates only |
| AP16 | Simplest sufficient implementation | SQLite + stdlib HTTP workers; no queue/broker infrastructure |

## Key rules
* Agent and component retirement are separate decisions; lifecycle **coordination** never implies lifecycle **inheritance**.
* Registry state, desired runtime state and observed runtime state are separate fields.
* No model or executor can approve its own transition or certify its closure (`SELF_CERTIFICATION`).
* Reversible controls (admission close, brownout, drain) precede irreversible operations (grant revocation D11, runtime removal D12).
* Archive, retirement, restoration and permanent purge are four different operations with different authority.
* Business-process accountability (capability owner, obligations) differs from technical execution accountability (execution operator).

State machines and the authority matrix: `LIFECYCLE_STATE_MACHINES.md` (generated from code).

# Reference architecture (as implemented)

```
Streamlit UI (11 workspaces, presentation only)
        │ HTTP + X-ALDW-Key (demo persona)         (no DB access, no lifecycle logic)
Control-plane API (FastAPI)  ── role checks, state machines (lifecycle.py), retirement engine (retire.py)
        │                                  │
   SQLite store  ◄───────────────  Evidence hash chain (events) + observations
   versioned objects, locks, steps,        ▲
   queue, idempotency                      │ every decision
        │
Gateway admission ─► Worker process per deployment (stdlib HTTP + queue poller + heartbeat)
                         │ delegated agent token                  ▲ scheduler/queue re-check at dequeue
                         ▼
              Shared MCP server (official SDK, streamable-http, stateless)
              AuthGate (HTTP) + per-tool authorize()  ──►  synthetic finance data (COMP-FINDATA)
External non-agent consumers (EXT-DASH, EXT-CLOSE) use their own grants against the same MCP server.
```

## Enforcement layers (all server-side; a hidden/disabled UI button is never a boundary)
| Layer | Check | Code |
|---|---|---|
| Control-plane API | persona key → roles; service-layer transition rules | `api.py`, `lifecycle.transition` |
| Gateway | delegated token + lifecycle admission | `retire.gateway_invoke` |
| Worker HTTP (cached endpoint) | token + admission, independent of gateway | `runtime.direct_invoke`, `worker.py` |
| Queue / scheduler | identity + admission **re-checked at execution time** | `runtime.process_job` |
| MCP HTTP + tool | token signature, revocation, grant scope, agent lifecycle, deployment scope | `mcp_server.AuthGate`, `guard()` |

## Execution profiles
| Profile | Runtime | Evidence class | Use |
|---|---|---|---|
| LOCAL_FULL (`scripts/run_stack.py`) | real MCP server + 4 worker OS processes + API + UI | EXECUTED_LOCAL_SANDBOX | Primary demonstration, live-stack tests |
| IN-PROCESS (tests, scenario lab) | simulated workers, direct tool calls (**not MCP protocol**) | EXECUTED_LOCAL_SANDBOX (runtime=INPROC) | Isolated per-session scenarios |
| FIXTURE_MODEL | scripted, labelled model responses | SYNTHETIC_FIXTURE | Model-capable path without inference |
| LIVE_MODEL | — | — | `DEFERRED_NOT_AUTHORIZED` (always denied) |
| REPLAY_ONLY (`showcase/`) | static JSON, no controls | recorded EXECUTED_LOCAL_SANDBOX | Future public showcase (not published) |

## Dependency graph
Typed, directed `MultiDiGraph` (NetworkX) over persisted `dependency` objects with all fields required by the specification. Forward/reverse traversal, transitive impact, cycles, SCC, shared-asset analysis (declared ownership vs observed consumers), orphans, environment-boundary check, declared-vs-observed reconciliation, and bounded completeness (`VERIFIED_WITHIN_SCOPE / PARTIALLY_VERIFIED / UNKNOWN / STALE / CONFLICTING`).

## Retirement workflow (D01–D18)
Persisted per step (`steps` table): `INTENT → DONE | FAILED | WAITING | SKIPPED`, with attempts, idempotent re-drive after restart, transient retry ×3, resource locks, run lease, optimistic versions. D09 brownout waits on the **simulated** clock; D10 waits on open finance obligations; D15 probes every exposed path (gateway, direct endpoint, port, scheduler queue, cached token at tool layer and MCP protocol); D16 compares survivors to the D02 baseline digests; D17 closure requires an independent validator and evidence for every criterion; D18 creates component retirement *candidates* only.

## Adapter boundary
`LocalSandboxAdapter` implements the 11 proposed operations with a capability matrix (supported/mutates/auth/scope/idempotent/verification/reversibility). AWS AgentCore, Microsoft, Google, SAP BTP/Joule and CMDB adapters are **DISABLED_DOCUMENTATION_ONLY**; no vendor API is claimed.

## Deployment feasibility
Local: Python 3.13, SQLite (WAL), no extra infrastructure. Multi-user hosted use would need PostgreSQL, a real IdP, durable queue and hardened worker sandboxing – **not provided**. Streamlit Community Cloud persistence could not be verified (source A04 returned 404) so the public profile is replay-only.

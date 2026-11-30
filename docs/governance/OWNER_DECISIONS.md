# Owner decisions (ALDW v0.2 execution baseline)

Recorded from the owner-approved baseline supplied at the start of this session. They are recorded as **owner-approved as stated by the human owner in the prompt**; this document does not create or extend any authorization.

| ID | Decision | Status | Implemented as |
|---|---|---|---|
| D1 | Full implementation | OWNER_APPROVED | Gates G0–G7 executed locally |
| D2 | Replay-only public showcase after validation; publication needs separate approval | OWNER_APPROVED (publication NOT authorized) | `showcase/` + `scripts/build_replay.py`; **nothing published** |
| D3 | All three workloads | OWNER_APPROVED | A001, A002, A003 (`aldw/finance.py`) |
| D4 | Model provider selection deferred | OWNER_APPROVED | Provider-neutral `ModelProvider`; `LiveModel` always denied |
| D5 | Real MCP SDK implementation | OWNER_APPROVED | `aldw/mcp_server.py` (official SDK 1.29.1, streamable-http) |
| D6 | Full enterprise reference model | OWNER_APPROVED | `docs/architecture/REFERENCE_MODEL.md` |
| D7 | Simulated clock + configurable enterprise policies | OWNER_APPROVED | `Store.advance_days`, `DEFAULT_POLICY` |
| D8 | Local implementation only | OWNER_APPROVED | 127.0.0.1 only; static scan test AC41/AC42 |
| D9 | Enterprise Agent Lifecycle Reference Model v0.2 is a project reference model | OWNER_APPROVED | Not an industry standard; no ISO claim |

## Authority boundaries in force (NOT authorized)
Model API expenditure · live model inference (`DEFERRED_NOT_AUTHORIZED`) · Git writes (none performed) · external deployment/publication · SAP access · destructive purge outside isolated synthetic fixtures · credential extraction.

## Not re-asked
Per the baseline, D1–D9 were not re-requested. Material scope conflicts found: none that required escalation. Missing prerequisites reported instead: see `FINDINGS_REGISTER.md` (v0.1 review PDF and GPT directive absent).

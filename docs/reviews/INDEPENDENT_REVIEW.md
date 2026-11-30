# Independent architecture review (implementer's challenge of spec v0.1 → v0.2)

Reviewer: Claude Code (implementation owner), challenging the master prompt as instructed. **This is not the independent GPT review**; independent acceptance (G6) by GPT/human owner is still required. Classifications: ACCEPT / ACCEPT_WITH_MODIFICATION / REJECT / REQUIRES_EVIDENCE / REQUIRES_OWNER_DECISION.

| # | Topic | Original proposal | Assessment | Class | Sev | Resolution in v0.2 | Validation |
|---|---|---|---|---|---|---|---|
| 1 | Lifecycle states | 8 agent states + REJECTED/CANCELLED | Sufficient; RESTORATION needs a path; suspension must stay orthogonal | ACCEPT_WITH_MODIFICATION | P2 | Added `RETIRED→PILOT` (engine-only restore); `RETIREMENT_IN_PROGRESS→DEPRECATED` for reopened assessment | AC05, X01, X02 |
| 2 | Retirement states | 11 states | Need paths for stale plan and brownout surprise | ACCEPT_WITH_MODIFICATION | P1 | `APPROVED/AWAITING_APPROVAL→ASSESSING`, `EXECUTING→BLOCKED` | AC24, X01 |
| 3 | Agent vs component ownership | separate | Correct; ownership must be *declared*, never derived | ACCEPT | P1 | `ownership_classification` explicit; `shared_analysis` flags disagreements only | AC13 |
| 4 | Dependency discovery | declared + observed | Observation cannot prove absence; observed-only edges must make completeness UNKNOWN | ACCEPT_WITH_MODIFICATION | P0 | scoped completeness; brownout detector | AC14, X01 |
| 5 | Retirement sequencing D01–D18 | linear | Baseline (D02) must precede state change; D09 brownout must be time-based; D10 may wait indefinitely (WAITING not FAILED) | ACCEPT_WITH_MODIFICATION | P1 | agent→`RETIREMENT_IN_PROGRESS` moved to D08; WAITING status | smoke + AC18 |
| 6 | Authority model | per-role matrix | No role approves everything; closure must exclude executor | ACCEPT_WITH_MODIFICATION | P0 | validator ≠ executor; risk-based approval policy | AC37/38 |
| 7 | Security model | gateway + worker + identity + MCP | All layers needed: cached endpoints and queued work bypass gateways | ACCEPT | P0 | 5 enforcement layers; D15 probes each | AC07–AC10, live stack |
| 8 | Evidence model | digests | A digest ≠ non-repudiation; SQLite ≠ immutable | ACCEPT_WITH_MODIFICATION | P1 | hash chain + manifest + standalone verifier; limits documented | AC35/36 |
| 9 | Streamlit topology | UI + API | UI must be API-only; public profile cannot rely on Community Cloud persistence (A04 unverifiable) | ACCEPT_WITH_MODIFICATION | P1 | UI has no DB access; replay-only public profile | AC41–AC43 |
| 10 | Finance scenarios | 3 agents | Suitable; need A2A + external period-close consumer + pending obligation to be meaningful | ACCEPT | P2 | A003→A002, EXT-CLOSE, accrual obligation | AC17, AC18 |
| 11 | Deterministic vs model-driven | modes | Fixture ≠ live; live must be denied, never mocked as PASS | ACCEPT | P0 | `LIVE_MODEL` denied; fixture labelled SYNTHETIC_FIXTURE | AC40 |
| 12 | Tech stack | FastAPI/Pydantic/SQLAlchemy/SQLite/NetworkX/Plotly | SQLAlchemy and Plotly unnecessary (overengineering); Graphviz via Streamlit suffices | ACCEPT_WITH_MODIFICATION | P3 | stdlib `sqlite3`; `st.graphviz_chart` | – |
| 13 | Token model | not specified | MCP authorization is OAuth-based (A02); local HMAC tokens are a simplification | REQUIRES_OWNER_DECISION | P2 | documented gap IR-03; production needs IdP | open |
| 14 | Research claims | cite 17 sources | 4+ sources unreadable (ISO ×2, SAP, OTel/Streamlit) – cannot support claims | REQUIRES_EVIDENCE | P1 | register marks ACCESS_LIMITED; no ISO claim | SOURCE_REGISTER |
| 15 | Spec inputs | v0.1 review, GPT directive | Not in workspace → F02–F14, F17–F18, F20–F38 and AC45–AC67 cannot be assessed | REQUIRES_EVIDENCE | P1 | rows kept `SOURCE_MISSING`; nothing invented | FINDINGS_REGISTER |

## Change log v0.1 → v0.2
Owner baseline supersedes the reduced-MVP recommendation (full scope, D1–D9) · real MCP SDK server · scope-aware retirement (agent/version/deployment/capability/component) · brownout + simulated clock + policy catalog · restoration & isolated-fixture purge · F/AC register with SOURCE_MISSING handling · extension criteria ALDW-X01–X05 · replay-only profile.

## Residual weaknesses (honest)
Single-node SQLite; local HMAC tokens; persona-key auth; in-process scenario lab not MCP; no live inference; research partially complete; evidence integrity only tamper-evident; Windows-specific pid handling (ctypes) tested on Windows only.

# ALDW v0.3.1 – Browser regression & smoke report (2026-11-30)

Harness: `scripts/ui_full_regression.py` (Playwright, drives the REAL UI) run through `scripts/local_regress.py`, which starts the app exactly as Streamlit Community Cloud does (hosted profile, no `ALDW_API`).
Backend suite: `python -m pytest tests -q` -> **58 passed**.

## 15-agent retirement journey (stage 1 -> 5, guided mode, through the UI)
Each run: pick agent -> footprint -> start retirement -> plan -> acknowledge consumers -> dry-run (0 mutations) -> 3 approvals -> execute (brownout, auto-play) -> verify (all denied paths, no regression vs baseline) -> close as independent validator -> what-changed table -> Live-run listing.

| Agent | Technology | Result |
|---|---|---|
| A001 Accrual | SAP | PASS (3 consumer acknowledgements) |
| A002 GR/IR Reconciliation | SAP | PASS (A012, A003 acknowledged) |
| A003 AP Exception | SAP | PASS |
| A004 Requisition Triage | SAP | PASS |
| A005 Sales Order Exception | SAP | PASS |
| A006 Lead Qualification | Salesforce | PASS |
| A007 Case Triage | Salesforce | PASS |
| A008 Renewal Risk (last Salesforce consumer) | Salesforce | PASS |
| A009 Policy Q&A | AI Foundation | PASS |
| A010 Contract Review | AI Foundation | PASS |
| A011 Master Data Steward | AI Foundation | PASS |
| A012 Order-to-Cash Reconciler | SAP + AWS | PASS |
| A013 Cloud Cost Allocation | SAP + AWS | PASS |
| A014 Demand Forecast | SAP + GCP | PASS |
| A015 Invoice Document AI | SAP + GCP | PASS |

Note: the first all-agents pass ran two suites in parallel on one machine; 11 agents failed on timing only. Re-run in isolation: 10/11 passed, A009 passed on its own re-run (13/13 checks).

## Other phases (all PASS on the final run)
| Phase | Checks |
|---|---|
| Page sweep: 11 pages + every tab on each | 47 |
| Home: 8 advisor chips, free-text, write-intent refusals, 3 navigation buttons, 5 stage buttons, 7 scenario presets | 28 |
| Operate: run every one of the 15 agents in DETERMINISTIC and FIXTURE_MODEL, live-model denial, dependency drill-down for every shared component, evidence/hash-chain tabs | 60 |
| 21 hands-on simulations (all groups) | 21 |
| Architecture: replay (3 scenarios, 4x speed), all 7 architecture tabs, every platform drill-down, reference tabs | 21 |
| Build: drill-down of 15 agents; full development cycle for each of the 5 technology profiles (register -> gates -> pilot -> production -> deploy -> suspend/resume -> run -> retire -> close) | 5 x 9 + 24 |
| Negative: auditor cannot start retirement / execute (server-side rejection), sandbox reset, second visitor isolated | 4 |

## Defects found and fixed in v0.3.1
1. **Agent selector ignored the user's choice** (Stages 1-5 snapped back to the scenario's agent, so only 7 of 15 agents were reachable). Fixed with a selector that follows external focus changes but keeps the user's own choice (`ui/view_journey.py`).
2. **Stage banner showed a stale agent** for one render after switching (`ui/common.py`).
3. **Sandbox exhaustion on the public app**: closed browser tabs never released their sandbox, so about 40 visits locked everybody out for 2 hours. Idle sandboxes (10 min) are now reclaimed when the cap is reached; active ones are never evicted (`aldw/hosted.py`, test added).
4. **Newly registered agent was not selectable** until another interaction; the page now re-renders immediately (`ui/view_build.py`).
5. Direct URL `/home` shows a Streamlit "Page not found" dialog (the default page lives at `/`). Documented; use `/`.

## Known limits (unchanged)
Free Streamlit Community Cloud is slow with several concurrent sessions; sandboxes are in-process and simulated; no live model inference; platforms are modelled, not tenant-verified; the UX review remains a self-review.

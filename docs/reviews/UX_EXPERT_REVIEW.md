# UX expert review — ALDW v0.3 cockpit

**Reviewer disclosure.** This is a structured heuristic evaluation performed by the implementer in a UX-reviewer role, using real screenshots from browser runs (`scripts/ui_sweep.py`, `scripts/ui_journey_e2e.py`, `scripts/verify_ui.py`). It is **not** an independent review by a human UX specialist. The baseline forbids extra agents without approval, so none was spawned; an independent UX review remains an open action.

**Method.** Nielsen's 10 heuristics + task walk-through of the hardest task (retire a hybrid SAP+AWS agent through five stages as different personas) + structural comparison with the reference app's information architecture (grouped sidebar, stage template, advisor home, live run, complete architecture). The reference was used for **structure only**, not content or visuals.

## Information architecture (decision record)
| Choice | Rationale | Source |
|---|---|---|
| Sidebar groups: Start · Retirement journey (5 numbered stages) · Build · Operate · Architecture · Reference | Numbered journey gives one obvious main path; other groups are secondary. 11 entries, but only 1 + 5 are on the critical path (earlier 11 flat tabs were a confusing menu). | Reference structure; owner feedback |
| One stage template (lead persona, question, how, deliverable, scenario, stepper, "Next" callout) | Same mental model on every stage; content data-driven (`ui/content.py`) so stages cannot drift. | Reference structure |
| Global context in sidebar: Scenario · Guided mode · Technical details · Persona | Scenario sets the agent in focus everywhere; guided mode lets a public visitor click through without role-switching; technical details discloses depth on demand. | Reference ("Technical details", scenario selector) |
| Advisor home (question → plan → trace → answer; read-only; refuses writes) | Natural entry for first-time users; shows how the typed tool layer works; never mutates. | Reference ("Ask the agents") |
| Live run replay + Complete architecture tabs | Teaches the architecture by following a real run; labelled MODELLED; "Live interfaces reached: 0". | Reference |

## Findings and disposition
| # | Heuristic | Finding (evidence) | Sev | Disposition |
|---|---|---|---|---|
| U1 | Visibility of system status | Header/eyebrow hidden under Streamlit's fixed toolbar | P2 | **Fixed and visually verified** (top padding) |
| U2 | Visibility of system status | Selectors showed stale state ("VERIFYING" for a COMPLETED retirement; cache TTL) | P1 | **Fixed and visually verified** (state-bearing selectors read fresh) |
| U3 | Aesthetic & minimalist design / efficiency | ~500 px of explainer above the first action on every stage | P2 | **Fixed and visually verified**: explainer collapsed into "How this stage works"; question, stepper and one-line deliverable stay above the fold |
| U4 | Help users know what to do next | No explicit next step / responsible persona | P1 | **Fixed and visually verified**: "Next:" callout per stage derived from retirement state |
| U5 | Recognition over recall | Truncated KPI value ("Hybrid …") | P3 | **Fixed** in code (technology moved to a caption); not separately re-screenshotted |
| U6 | Match with the real world | Landscape diagram listed agents in arbitrary order | P3 | **Fixed** in code (grouped by technology profile); not separately re-screenshotted |
| U7 | Error prevention | Wrong-persona action is possible when guided mode is off | — | **By design**: server rejects with code + message; shown inline (teachable) |
| U8 | Consistency | Prompt chips truncated in 4-column layout | P3 | **Fixed** in code (2 columns, full width); not separately re-screenshotted |
| U11 | Consistency / error prevention | Changing the Scenario did not move the agent selector: focus snapped back to the previous agent, so journeys for presets A/C/E could not start (found by the browser journey run) | P1 | **Fixed and verified**: selectors follow the focus; journeys A, B, C, D, E, F now pass and assert the expected agent was retired |
| U12 | Trust / correctness | Phantom "unknown dependency" blocked a retirement after an earlier retirement in the same estate (found by the browser run: historical observations by a retired agent and calls to a retired callee re-registered as OBSERVED_ONLY edges) | P1 | **Fixed** in `depgraph.observed_pairs` + regression test `test_stale_caller_of_retired_agent_does_not_create_phantom_dependency`; journey E re-verified |
| U9 | Accessibility | State conveyed with colour + text pills; no colour-only signals; graphviz diagrams not screen-reader friendly | P3 | Partially mitigated (tables carry the same facts); open |
| U10 | Flexibility | Auto-play button collapses stage 3 to one click for demos; manual steps remain | — | Kept |

## Residual UX risks (honest)
* Streamlit reruns on every interaction; graphviz diagrams re-render (acceptable at this size).
* Replay "Play" blocks the script while animating (no pause); the slider provides manual stepping.
* No mobile-optimised layout was tested; desktop 1500 px only.
* Only the happy path of the hybrid scenario was driven through the browser; other presets were driven where listed in `SESSION_HANDOVER.md`.
* No usability test with real users was performed.

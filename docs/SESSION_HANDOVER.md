# ALDW v0.3 – Session handover (single authoritative state document)

- Workspace root: the repository root (a standalone git repository since the owner asked for a GitHub repo; the parent home-directory repo is untouched).
- Date: 2026-11-30 (real). Business calendar in the app is **simulated**.
- Baseline: ALDW Reference Model v0.2 (project reference model; no industry/ISO claim) + **v0.3 owner request**: multi-platform estate, grouped cockpit UX modelled on the reference app's *structure only*, UX review.
- Implementation owner: Claude Code (no subagents used). Independent acceptance (G6) and independent UX review: **NOT yet done**.

## What v0.3 added (see `docs/architecture/ESTATE_MODEL_V03.md`)
* **15 agents / 5 technology profiles / 5 platforms**: SAP-specific (A001–A005), Salesforce-specific (A006–A008), custom on AI Foundation (A009–A011), hybrid SAP+AWS (A012–A013), hybrid SAP+GCP (A014–A015); dedicated vs shared components; layered credentials (shared platform credential ← dedicated platform principal ← agent MCP grant); cross-platform A2A calls.
* **Retirement semantics**: shared components DETACH (never deleted); last-known-consumer → `REVIEW_FOR_RETIREMENT` + candidate + separate COMPONENT retirement; dedicated platform principals revoked (D11); dependency edges ENDED (history kept) and re-activated on restore; peer calls degrade visibly; read-only what-if preview.
* **Development cycle**: register agent (AGENT_OWNER) → gates → PILOT/PRODUCTION → deploy (EXEC_OPERATOR) → run → retire.
* **Governance advisor**: deterministic, read-only orchestrator over typed READ tools; refuses write intents.
* **UI restructured** (reference app *structure only*): sidebar groups Start / Retirement journey (5 numbered stages) / Build / Operate / Architecture (Live run replay, Complete architecture) / Reference; global context (scenario, guided mode, technical details, persona); one data-driven stage template; honesty banners; footer disclaimer; "Next:" callouts.
* **21 simulations** (12 original + 9 new platform/technology scenarios), each in an isolated sandbox, with replayable timelines.

## Gate status (evidence, not volume)
| Gate | Status | Evidence |
|---|---|---|
| G0–G4 | DONE (local; with the source gaps below) | as in v0.2 handover; tests AC01–AC44, ALDW-X01–X05 still PASS |
| G5 UI + end-to-end | DONE (local) | `scripts/verify_ui.py`: all 11 pages load with no exceptions; full journeys through the **real browser UI** (guided mode) passed for presets **D (Hybrid SAP+AWS A012), B (Salesforce A006), A (SAP A004 with GCP peer), C (AI Foundation A009), E (Hybrid SAP+GCP A014), F (A008)**, each asserting the *expected* agent was retired |
| G6 independent acceptance / UX review | **PENDING** | `docs/reviews/UX_EXPERT_REVIEW.md` is a self-review (disclosed) |
| G7 replay-only showcase | DONE (prepared, **not published**) | `showcase/replay/replay.json` rebuilt with 21 recorded runs |

## Tests executed (this session)
* `python scripts/build_matrix.py` → **57 passed, 0 failed** (176 s). Matrix: **57 PASS** (AC01–AC44 + ALDW-X01–X13), **0 FAIL**, **23 SOURCE_MISSING** (AC45–AC67; not counted as passed). `docs/governance/ACCEPTANCE_CRITERIA.md`.
* Live-process suite (real MCP + **16** worker OS processes): PASS inside the 54.
* Browser: `scripts/verify_ui.py <out> D B A C E F` (run in two batches because of tool time limits): sweep rc 0 (11 pages, 0 errors); journeys D, B, A, C rc 0 in one run; A, E, F rc 0 in the next run (after two fixes below).
* **Defects found by the browser runs and fixed:** (1) scenario change did not move the agent selector → journeys could not start; (2) a retired agent's historical observations and a stale caller of a retired callee were re-registered as OBSERVED_ONLY dependencies, blocking later retirements (regression test added); plus UX items U1–U8 in the UX review.

## Artifact hashes (SHA-256)
Aggregate of 86 source/doc files (excluding this handover): `f60517309ea573669f247f4d25a3cfe1b56fec2be057a9aad789d90a227129ac` · `aldw/retire.py` fc01f436a8109824… · `aldw/estate.py` fdf245dfe1802ce9… · `aldw/advisor.py` 4dcf68619629c485… · `ui/view_journey.py` 8d674ef9ee0a9c18… · `ac_results.json` d5cda7d3703e8782… · `replay.json` 1c0131e68dda392a… (first 16 hex).

## Hosting (added after v0.3 UX work, on the owner's explicit request)
* **Hosted profile** (`aldw/hosted.py`, `ui/client.py`): with no `ALDW_API`, every browser session gets a private in-process sandbox (own SQLite estate, simulated workers); cap 40 sandboxes, 2 h TTL, Reset button. Verified with `scripts/verify_hosted.py out D B` (sweep rc 0; journeys D and B rc 0 through the real UI) and `tests/test_hosted.py` (3 tests: isolation, cap/TTL, in-process labelling + role enforcement).
* **Deployment details:** `docs/DEPLOYMENT_STREAMLIT.md` (main file `ui/app.py`, Python 3.13, no secrets, `requirements.txt`, `.streamlit/config.toml`).
* **GitHub:** repository created on the owner's request (see README / owner message for the URL); **private by default**. The Streamlit deployment itself is **performed by the owner** in Streamlit Community Cloud; nothing was deployed by the implementer.
* Owner decision D2 (replay-only public showcase) is superseded by this explicit hands-on hosting request; replay-only (`showcase/replay_app.py`) remains available.

## Not done / limitations (read before relying on any claim)
1. **F02–F14, F17–F18, F20–F38 and AC45–AC67 are unassessed** – the v0.1 review PDF and the GPT revalidation directive were not supplied; nothing invented.
2. **No live model inference** (`DEFERRED_NOT_AUTHORIZED`). The advisor is a **deterministic keyword planner** (unrecognised questions fall back to an estate overview); `FIXTURE_MODEL` is scripted.
3. **Platforms are modelled**, not tenant-verified; no vendor API was called; adapters disabled.
4. **Reference apps**: `finance-reconciliation-agent` only rendered a spinner; `bdc-transition-agent` was read for **structure only** (sidebar grouping, stage template, advisor home, live-run replay, complete-architecture tabs). No content, visuals or branding were copied; no claim of equivalence. Footer carries the owner's name per the pattern of their own app.
5. **UX review is a self-review** (no independent human UX specialist, no user testing); desktop 1500 px only; replay "Play" blocks while animating.
6. Research incomplete (ISO 5338/42001, SAP Joule, OTel, Streamlit-persistence unreadable; several topics not researched).
7. Auth is demo persona keys + local HMAC tokens; all approvals are `DEMO_APPROVAL`; SQLite single node; evidence chain tamper-evident only; calendar simulated.
8. **Operational note:** background processes started from separate tool calls were repeatedly reaped in this environment; `scripts/verify_ui.py` keeps stack, UI and browser inside one process lifetime for that reason. `scripts/run_stack.py` is fine for interactive use in a normal terminal.
9. No public deployment performed, no cloud/SAP access, no credentials used, no paid API calls. Git: a repository was created and pushed only after the owner asked for it.

## Run / recover
`python scripts/run_stack.py --fresh` (UI port printed; default 8501) · tests `python -m pytest tests -q` · full proof run `python scripts/build_matrix.py` · browser proof `python scripts/verify_ui.py <out_dir> D B A C E F` · regenerate registers `scripts/build_research_docs.py`, `scripts/build_arch_docs.py`, `scripts/build_replay.py` · state `artifacts/live/aldw.db` (+`.key`, `.users.json`: local secrets, git-ignored).

## Pending approvals / owner actions
1. Supply the v0.1 review PDF + GPT directive → map F/AC rows.
2. Independent G6 review and an independent human UX review (authorize a reviewer agent or a human).
3. Separate decisions: model provider/spend (D4), publication of the replay showcase (D2), any Git write.

## Next executable action
Start the cockpit (`scripts/run_stack.py --fresh`), pick Scenario D in the sidebar, and walk stages 1→5 as guided personas; then toggle Guided mode off and try a stage as the wrong persona to see server-side rejection.

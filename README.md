# ALDW – Enterprise Agent Lifecycle & Decommissioning Workbench (v0.3, local)

Evidence-backed local reference implementation: **15 agents across SAP, Salesforce, a custom AI Foundation and hybrid SAP+AWS / SAP+GCP profiles**, with dedicated vs shared components and layered credentials. An agent can be **retired while shared platform components and every surviving agent and consumer keep working**; a shared component that loses its last consumer becomes a separate retirement candidate, never an auto-delete. Synthetic finance data only. **Not** an industry standard, not certified, not production-ready. No SAP, no cloud, no paid model calls (live inference `DEFERRED_NOT_AUTHORIZED`).

## Run
```powershell
pip install -e .                              # or: pip install fastapi uvicorn httpx pydantic networkx mcp streamlit pandas pytest
python scripts/run_stack.py --fresh           # MCP server + 16 worker processes (one per deployment) + API + Streamlit UI (127.0.0.1)
python scripts/e2e_api.py <api_url> artifacts/live/aldw.db.users.json   # scripted end-to-end A001 retirement via the API
python -m pytest tests -q                     # 54 tests incl. real-process MCP/worker suite (~3 min)
python scripts/verify_ui.py out D B A C E F   # drives full retirement journeys through the real browser UI
python scripts/build_matrix.py                # regenerates ACCEPTANCE_CRITERIA.md from an executed run
python scripts/verify_evidence.py <export_dir>  # stdlib-only evidence verification
python scripts/build_replay.py                # replay-only showcase bundle (not published)
```

## Layout
`aldw/` domain, store, lifecycle, retirement engine, estate model, advisor, dependency graph, runtime/adapter, MCP server, API · `ui/` Streamlit cockpit (grouped navigation: Home, 5-stage retirement journey, Build, Operate, Architecture, Reference; API-only) · `tests/` · `scripts/` · `docs/` · `showcase/` replay-only bundle.

## Read first
`docs/SESSION_HANDOVER.md` → `docs/architecture/ESTATE_MODEL_V03.md` → `docs/reviews/UX_EXPERT_REVIEW.md` → `docs/governance/ACCEPTANCE_CRITERIA.md` (generated from real results) → `docs/governance/FINDINGS_REGISTER.md` (note SOURCE_MISSING rows).


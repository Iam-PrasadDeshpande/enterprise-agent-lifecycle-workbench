# Deploying ALDW on Streamlit Community Cloud

## Settings to enter (share.streamlit.io → *Create app* → *Deploy a public app from GitHub*)
| Field | Value |
|---|---|
| Repository | `Iam-PrasadDeshpande/enterprise-agent-lifecycle-workbench` |
| Branch | `main` |
| **Main file path** | **`ui/app.py`** |
| App URL (suggested) | `aldw-agent-lifecycle` (any free subdomain) |
| Python version (Advanced settings) | **3.13** (the version the 54 tests and browser journeys were run on; 3.12 is untested) |
| Secrets | **none required** — leave empty. No API keys, no model calls, no cloud or SAP credentials are used. |
| Dependencies | `requirements.txt` at the repo root is detected automatically (all versions pinned). |
| Theme / config | `.streamlit/config.toml` at the repo root is picked up automatically. |

Private repository? Community Cloud can deploy private repos if you grant it access when you sign in with GitHub (*Authorize Streamlit → repository access*). The app itself can still be shared publicly from the app's *Share* settings.

## What runs when hosted (the HOSTED profile)
Streamlit Cloud runs **one Python process**, so the local multi-process stack (MCP server, 16 worker processes, API) is **not** used. With no `ALDW_API` set, `ui/client.py` switches to the hosted transport (`aldw/hosted.py`):

* every visitor session gets a **private sandbox**: its own SQLite estate (15 agents, 5 platforms) in a temp directory, the real control-plane code (roles, state machines, retirement engine, evidence chain), **in-process simulated workers**, and an in-process client;
* sessions **cannot see or affect each other** (separate databases and keys; tested), the number of concurrent sandboxes is **capped at 40**, and each is discarded after **2 hours** (a *Reset my sandbox* button is in the sidebar);
* nothing leaves the process: no outbound calls, no credentials, no model inference (live inference stays `DEFERRED_NOT_AUTHORIZED`), no SAP/Salesforce/AWS/GCP connection;
* tool calls are **in-process, not MCP protocol** and the calendar is **simulated** — labelled in the UI. Real MCP + OS worker processes are only in the local stack (`scripts/run_stack.py`).

## Honest limits of the hosted app
* Community Cloud **sleeps idle apps** and restarts them; sandboxes are lost on restart (by design, nothing is persisted).
* Memory is limited (about 1 GB per app): the 40-session cap keeps this bounded, but heavy simultaneous use will show the "sandboxes busy" message.
* The Community Cloud persistence/filesystem documentation could not be read during research (source A04 returned 404); the design therefore **assumes nothing about persistence** beyond a writable temp directory.
* Hosting makes the demo public: it contains **synthetic data only**. The owner decision D2 originally approved a *replay-only* public showcase; this hands-on hosted profile is a **new owner request** and is isolated and capped as described. Replay-only remains available (below).

## Alternative: replay-only public app (no controls)
Main file path `showcase/replay_app.py` (needs only `streamlit` + `pandas`; it reads `showcase/replay/replay.json`, 21 recorded runs). Use it if you prefer zero interactive surface.

## Verify before/after deploying
```bash
python scripts/verify_hosted.py out D B     # launches `streamlit run ui/app.py` exactly like Cloud (no ALDW_API), sweeps all 11 pages, drives full journeys in a browser
python -m pytest tests/test_hosted.py -q     # isolation, capacity cap, TTL sweep, role enforcement, in-process labelling
```

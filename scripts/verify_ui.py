"""One-shot UI acceptance run: start the full stack (MCP + workers + API + Streamlit), sweep all pages, drive journeys through the real UI, tear down.
Usage: python scripts/verify_ui.py <out_dir> [preset ...]     default presets: D   (e.g.  D B F)   Exit 1 on any failure."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aldw.stack import Stack
from aldw.runtime import free_port, port_open

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
presets = sys.argv[2:] or ["D"]
art = ROOT / "artifacts" / "verify_ui"
shutil.rmtree(art, ignore_errors=True); art.mkdir(parents=True)
st = Stack(art / "aldw.db").start()
env = dict(os.environ, ALDW_DB=str(art / "aldw.db"), ALDW_MODE="PROCESS", ALDW_MCP_URL=st.mcp_url)
api_port, ui_port = free_port(), free_port()
api = subprocess.Popen([sys.executable, "-m", "uvicorn", "aldw.api:app_factory", "--factory", "--host", "127.0.0.1", "--port", str(api_port), "--log-level", "warning"], cwd=str(ROOT), env=env)
while not port_open(api_port): time.sleep(0.2)
uienv = dict(os.environ, ALDW_API=f"http://127.0.0.1:{api_port}", ALDW_KEYFILE=str(art / "aldw.db.users.json"))
ui = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "ui/app.py", "--runner.magicEnabled", "false", "--server.port", str(ui_port), "--server.address", "127.0.0.1",
                       "--browser.gatherUsageStats", "false"], cwd=str(ROOT), env=uienv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not port_open(ui_port): time.sleep(0.2)
base = f"http://127.0.0.1:{ui_port}"
print("stack up:", base, flush=True)
rc = 0
try:
    r = subprocess.run([sys.executable, "scripts/ui_sweep.py", base, str(out / "sweep")], cwd=str(ROOT), capture_output=True, text=True)
    print("SWEEP rc", r.returncode, r.stdout[-1500:], r.stderr[-600:], flush=True); rc |= r.returncode
    for pset in presets:
        r = subprocess.run([sys.executable, "scripts/ui_journey_e2e.py", base, str(out / f"journey_{pset}"), pset], cwd=str(ROOT), capture_output=True, text=True)
        print(f"JOURNEY {pset} rc", r.returncode, r.stdout[-1800:], r.stderr[-800:], flush=True); rc |= r.returncode
finally:
    for p in (ui, api): p.terminate()
    st.stop()
sys.exit(rc)

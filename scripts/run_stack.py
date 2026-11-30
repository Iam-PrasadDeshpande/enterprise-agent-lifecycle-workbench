"""Start the full local stack: MCP server + worker processes + control-plane API + Streamlit UI (127.0.0.1 only).
Usage: python scripts/run_stack.py [--fresh] [--ui-port 8501]"""
import argparse, os, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aldw.stack import Stack
from aldw.api import Platform

ap = argparse.ArgumentParser(); ap.add_argument("--fresh", action="store_true"); ap.add_argument("--ui-port", type=int, default=8501)
a = ap.parse_args()
art = ROOT / "artifacts" / "live"
if a.fresh and art.exists():
    shutil.rmtree(art, ignore_errors=True)
art.mkdir(parents=True, exist_ok=True)
st = Stack(art / "aldw.db").start(with_api=False)
env = dict(os.environ, ALDW_DB=str(art / "aldw.db"), ALDW_MODE="PROCESS", ALDW_MCP_URL=st.mcp_url)
from aldw.runtime import free_port, port_open
api_port = free_port()
api = subprocess.Popen([sys.executable, "-m", "uvicorn", "aldw.api:app_factory", "--factory", "--host", "127.0.0.1", "--port", str(api_port), "--log-level", "warning"], cwd=str(ROOT), env=env)
for _ in range(100):
    if port_open(api_port): break
    time.sleep(0.1)
uienv = dict(os.environ, ALDW_API=f"http://127.0.0.1:{api_port}", ALDW_KEYFILE=str(art / "aldw.db.users.json"))
ui = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "ui/app.py", "--runner.magicEnabled", "false", "--server.port", str(a.ui_port), "--server.address", "127.0.0.1", "--browser.gatherUsageStats", "false"], cwd=str(ROOT), env=uienv)
print(f"MCP {st.mcp_url} | API http://127.0.0.1:{api_port} | UI http://127.0.0.1:{a.ui_port}", flush=True)
try:
    ui.wait()
finally:
    for p in (ui, api): p.terminate()
    st.stop()

"""Start the HOSTED profile locally exactly like Community Cloud (no ALDW_API), run ui_full_regression phases against it, stop. Usage: local_regress.py <out> <phase> [arg]"""
import os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aldw.runtime import free_port, port_open
out, rest = sys.argv[1], sys.argv[2:]
port = free_port()
env = {k: v for k, v in os.environ.items() if not k.startswith("ALDW_")}
ui = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "ui/app.py", "--server.port", str(port), "--server.address", "127.0.0.1", "--server.headless", "true"], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not port_open(port): time.sleep(0.3)
try:
    rc = subprocess.run([sys.executable, "scripts/ui_full_regression.py", f"http://127.0.0.1:{port}", out, *rest], cwd=str(ROOT)).returncode
finally:
    ui.terminate()
sys.exit(rc)

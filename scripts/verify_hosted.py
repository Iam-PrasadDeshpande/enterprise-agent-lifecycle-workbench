"""Verify the HOSTED profile the way Streamlit Community Cloud runs it: `streamlit run ui/app.py` from the repo root with NO ALDW_API.
Sweeps all pages and drives full journeys through the real browser UI. Usage: python scripts/verify_hosted.py <out_dir> [preset ...]"""
import os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aldw.runtime import free_port, port_open

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
presets = sys.argv[2:] or ["D", "B"]
port = free_port()
env = {k: v for k, v in os.environ.items() if not k.startswith("ALDW_")}
ui = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "ui/app.py", "--server.port", str(port), "--server.address", "127.0.0.1", "--server.headless", "true"],
                      cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
while not port_open(port): time.sleep(0.3)
base, rc = f"http://127.0.0.1:{port}", 0
print("hosted profile up:", base, flush=True)
try:
    r = subprocess.run([sys.executable, "scripts/ui_sweep.py", base, str(out / "sweep")], cwd=str(ROOT), capture_output=True, text=True)
    print("SWEEP rc", r.returncode, r.stdout[-700:], r.stderr[-500:], flush=True); rc |= r.returncode
    for p in presets:
        r = subprocess.run([sys.executable, "scripts/ui_journey_e2e.py", base, str(out / f"journey_{p}"), p], cwd=str(ROOT), capture_output=True, text=True)
        print(f"JOURNEY {p} rc", r.returncode, r.stdout[-1500:], r.stderr[-600:], flush=True); rc |= r.returncode
finally:
    ui.terminate()
sys.exit(rc)

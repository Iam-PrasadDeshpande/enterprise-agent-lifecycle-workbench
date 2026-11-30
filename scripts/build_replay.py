"""G7: build the replay-only showcase bundle (static JSON from real local scenario runs). Does NOT publish anything."""
import hashlib, json, shutil, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aldw import scenarios
out = ROOT / "showcase" / "replay"; out.mkdir(parents=True, exist_ok=True)
tmp = tempfile.mkdtemp(); runs = {}
for n in scenarios.CATALOG:
    runs[n] = scenarios.run_scenario(n, tmp)
ac = json.loads((ROOT / "docs/governance/ac_results.json").read_text(encoding="utf8")) if (ROOT / "docs/governance/ac_results.json").exists() else {}
bundle = {"built_utc": datetime.now(timezone.utc).isoformat(), "profile": "REPLAY_ONLY", "catalog": scenarios.CATALOG, "runs": runs, "acceptance": ac,
          "notice": "Pre-recorded output of local sandbox runs (EXECUTED_LOCAL_SANDBOX, SIMULATED calendar, synthetic data). Not live. No controls, no credentials, no database."}
data = json.dumps(bundle, indent=1)
(out / "replay.json").write_text(data, encoding="utf8")
(out / "MANIFEST.json").write_text(json.dumps({"replay.json": hashlib.sha256(data.encode()).hexdigest(), "scenarios": len(runs), "all_passed": all(r["passed"] for r in runs.values())}, indent=1))
shutil.rmtree(tmp, ignore_errors=True)
print("replay bundle:", out, {k: v["passed"] for k, v in runs.items()})

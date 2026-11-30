"""Generates docs/architecture/LIFECYCLE_STATE_MACHINES.md and the authority matrix directly from aldw.domain (single source of truth)."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from aldw.domain import SMS, DEFAULT_POLICY
md = ["# Lifecycle state machines and authority matrix (generated from `aldw/domain.py`)", "",
      "Persistent lifecycle states, workflow execution steps (D01-D18) and continuous governance controls are separate. Operational suspension is an orthogonal flag on the agent, not a state.",
      "'governed workflow only' = transition may be performed solely by the persisted retirement engine, never directly by a user or the UI.", ""]
for k, sm in SMS.items():
    md += [f"## {k}", "", "| From | To | Authorized roles | Required gates | Reversible |", "|---|---|---|---|---|"]
    for (a, b), r in sm.items():
        md.append(f"| {a} | {b} | {', '.join(sorted(r['roles'])) or '(governed workflow only)'} | {', '.join(r['gates']) or '-'} | {'yes' if r['reversible'] else '**no**'} |")
    md.append("")
md += ["## Default enterprise policy (configurable, versioned)", "", "```"] + [f"{k}: {v}" for k, v in DEFAULT_POLICY.items()] + ["```"]
(ROOT / "docs/architecture/LIFECYCLE_STATE_MACHINES.md").write_text("\n".join(md), encoding="utf8"); print("ok")

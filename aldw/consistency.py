"""Registry state vs desired runtime state vs OBSERVED runtime state are kept separate; this detects drift (AP06)."""
from __future__ import annotations
from .store import Store
from .runtime import LocalSandboxAdapter


def detect(store: Store, adapter: LocalSandboxAdapter | None = None) -> list[dict]:
    ad = adapter or LocalSandboxAdapter(store)
    out = []
    for d in store.list("deployment"):
        ag = store.data("agent", d["agent_id"])
        live = ad.verify_state(d["id"])["running"]
        if d["desired_state"] == "STOPPED" and live:
            out.append({"resource": d["id"], "kind": "DESIRED_STOPPED_BUT_OBSERVED_RUNNING"})
        if d["desired_state"] == "RUNNING" and d["state"] == "DEPLOYED" and not live and ag["lifecycle_state"] in ("PILOT", "PRODUCTION"):
            out.append({"resource": d["id"], "kind": "DESIRED_RUNNING_BUT_NOT_OBSERVED"})
        if ag["lifecycle_state"] == "RETIRED" and live:
            out.append({"resource": d["id"], "kind": "REGISTRY_RETIRED_BUT_RUNTIME_LIVE"})
    for r in store.list("registry"):
        ag = store.data("agent", r["agent_id"])
        if ag["lifecycle_state"] == "RETIRED" and r["discoverable"]:
            out.append({"resource": r["id"], "kind": "RETIRED_AGENT_STILL_DISCOVERABLE"})
        if ag["lifecycle_state"] in ("PILOT", "PRODUCTION") and not r["discoverable"]:
            out.append({"resource": r["id"], "kind": "ACTIVE_AGENT_NOT_DISCOVERABLE"})
    return out

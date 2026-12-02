"""Operations & Economics read models: per-agent series, portfolio table, chargeback. Pure reads over the synthetic telemetry (SYNTHETIC_FIXTURE)."""
from __future__ import annotations
from . import signals as SG, telemetry as T, ops_config as C
from .store import Store


def _sum(rec, k): return sum(r[k] for r in rec)


def agent_view(s: Store, aid: str) -> dict:
    rec, ops = T.records(s, aid), T.ops(s, aid)
    sigs = SG.evaluate(s, aid)
    return {"agent": aid, "state": s.data("agent", aid)["lifecycle_state"], "telemetry": rec, "ops": ops, "signals": sigs, "assessment": SG.agent_assessment(s, aid),
            "thresholds": SG.config(s), "config_version": SG.config_version(s), "sources": C.SOURCES, "evidence_class": C.EVIDENCE_CLASS,
            "catalogue": {k: v for k, v in C.MODEL_CATALOGUE.items() if ops and k == ops["model_preset"]}}


def portfolio(s: Store) -> dict:
    sigs = SG.evaluate(s)
    by = {}
    for x in sigs: by.setdefault(x["agent"], []).append(x["type"])
    rows = []
    for a in sorted(s.list("agent"), key=lambda x: x["id"]):
        rec, ops = T.records(s, a["id"]), T.ops(s, a["id"])
        if not rec or not ops:
            rows.append({"id": a["id"], "name": a["agent_name"], "state": a["lifecycle_state"], "technology": a.get("technology"), "platforms": a.get("platforms", []),
                         "owner": a["business_owner"], "signals": by.get(a["id"], []), "telemetry": False})
            continue
        w = rec[-30:]; succ = _sum(w, "successful_outcomes"); b = SG.budget_state(rec, ops, SG.config(s))
        rows.append({"id": a["id"], "name": a["agent_name"], "state": a["lifecycle_state"], "technology": a["technology"], "platforms": a["platforms"], "owner": a["business_owner"],
                     "invocations_30d": _sum(w, "invocations"), "total_cost_30d": round(_sum(w, "total_cost_usd"), 2), "cost_per_outcome_30d": round(_sum(w, "total_cost_usd") / succ, 4) if succ else None,
                     "eval_score": round(rec[-1]["eval_score"], 3), "pass_threshold": rec[-1]["pass_threshold"], "budget_usd": ops["monthly_budget_usd"], "budget_pct": b["pct_of_budget"],
                     "signals": by.get(a["id"], []), "telemetry": True, "model_preset": ops["model_preset"]})
    live = [r for r in rows if r["telemetry"]]
    tot_cost = sum(r["total_cost_30d"] for r in live); tot_inv = sum(r["invocations_30d"] for r in live)
    owners = {}
    for r in live:
        o = owners.setdefault(r["owner"], {"owner": r["owner"], "agents": [], "cost_30d": 0.0, "invocations_30d": 0})
        o["agents"].append(r["id"]); o["cost_30d"] = round(o["cost_30d"] + r["total_cost_30d"], 2); o["invocations_30d"] += r["invocations_30d"]
    for o in owners.values(): o["share_pct"] = round(100 * o["cost_30d"] / tot_cost, 1) if tot_cost else 0.0
    return {"as_of": C.AS_OF, "window": "last 30 simulated days", "rows": rows, "signals": sigs, "config_version": SG.config_version(s), "thresholds": SG.config(s),
            "totals": {"agents": len(live), "invocations_30d": tot_inv, "total_cost_30d": round(tot_cost, 2), "agents_with_signals": sum(1 for r in live if r["signals"]),
                       "cost_per_invocation_30d": round(tot_cost / tot_inv, 4) if tot_inv else None},
            "chargeback": sorted(owners.values(), key=lambda o: -o["cost_30d"]), "evidence_class": C.EVIDENCE_CLASS}

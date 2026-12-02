"""Synthetic operations telemetry (SYNTHETIC_FIXTURE): one record per agent, per environment, per simulated day.
Deterministic (fixed seed, per-agent random stream), respects the simulated business calendar (weekends, period-close window).
Nothing is measured: every number is generated here or derived from generated numbers."""
from __future__ import annotations
import random, re
from datetime import date, timedelta
from . import ops_config as C
from .domain import DEFAULT_POLICY
from .store import Store


def derive(r: dict) -> dict:
    inv = r["invocations"]
    r["success_rate"] = round(r["successful_outcomes"] / inv, 6) if inv else None
    r["escalation_rate"] = round(r["human_escalations"] / inv, 6) if inv else None
    r["cost_per_successful_outcome"] = round(r["total_cost_usd"] / r["successful_outcomes"], 6) if r["successful_outcomes"] else None
    return r


def _num(aid: str) -> int: return int(re.sub(r"[^0-9]", "", aid) or 0)


def _ver(v: str):
    return tuple(int(x) for x in v.split("."))


def generate(aid: str, tech: str, host: str, *, days=C.DAYS, as_of=C.AS_OF, profile: str | None = None):
    """Return (records, params). `profile` overrides the designed behaviour (used for newly onboarded agents: 'healthy')."""
    n = _num(aid)
    rng = random.Random(f"{C.SEED}:{aid}:{profile or ''}")
    end = date.fromisoformat(as_of); start = end - timedelta(days=days - 1)
    preset = C.PRESET_BY_HOST[host]; cat = C.MODEL_CATALOGUE[preset]
    base = C.BASE_INV.get(aid, 100)
    kpi_name, kpi_target = C.KPI.get(aid, ("business_kpi_pct", 80))
    thr = 0.85 if n % 2 else 0.80
    tin, tout = 5000 + 300 * (n % 7), 800 + 60 * (n % 5)
    p50 = 600 + 70 * (n % 9)
    finance = tech.startswith("SAP") or tech.startswith("HYBRID_SAP")
    cw0, cw1 = DEFAULT_POLICY["close_window"]
    designed = profile is None
    recs = []; score = None
    for t in range(days):
        d = start + timedelta(days=t)
        mult = (0.45 if d.weekday() >= 5 else 1.0) * (1.5 if finance and cw0 <= d.day <= cw1 else 1.0) * rng.uniform(0.88, 1.12)
        if designed and aid == "A001": mult *= 1 + 0.003 * t
        if designed and aid == "A008": mult *= max(0.02, 1 - t / 52)
        inv = max(0, round(base * mult))
        users = max(1 if inv else 0, round(inv / rng.uniform(3.5, 5.5)))
        sess = max(1 if inv else 0, round(inv / rng.uniform(1.6, 2.4)))
        err = rng.uniform(0.004, 0.012)
        fail = round(inv * (err + 0.01)); esc = round(inv * rng.uniform(0.02, 0.05))
        succ = max(0, inv - fail - esc)
        tok_in = round(inv * tin * rng.uniform(0.9, 1.1)); tok_out = round(inv * tout * rng.uniform(0.9, 1.1)); tok_c = round(tok_in * rng.uniform(0.3, 0.4))
        llm = (tok_in * cat["price_in"] + tok_out * cat["price_out"] + tok_c * cat["price_cached"]) / 1e6
        run = 18.0 + inv * 0.012
        runs = (t + n) % 3 == 0
        if runs or score is None:
            score = 0.90 + 0.01 * (n % 5) + rng.uniform(-0.012, 0.012)
            if designed and aid == "A011" and t >= 55: score = 0.92 - 0.0045 * (t - 55) + rng.uniform(-0.004, 0.004)
        tcalls = inv * rng.randint(3, 6)
        denies = rng.choice([0, 0, 1, 1, 2]); inj = 1 if rng.random() < 0.03 else 0
        if designed and aid == "A003" and t >= days - 7: denies, inj = rng.randint(6, 9), rng.randint(1, 3)
        kv = kpi_target * rng.uniform(1.04, 1.15)
        if designed and aid == "A008": kv = kpi_target * rng.uniform(0.62, 0.78)
        recs.append(derive({"date": d.isoformat(), "agent_id": aid, "environment": C.ENV, "evidence_class": C.EVIDENCE_CLASS,
            "invocations": inv, "active_users": users, "sessions": sess, "avg_turns_per_session": round(rng.uniform(2.2, 3.6), 2),
            "input_tokens": tok_in, "output_tokens": tok_out, "cached_tokens": tok_c, "model_preset": preset,
            "llm_cost_usd": round(llm, 6), "runtime_cost_usd": round(run, 6), "total_cost_usd": round(llm + run, 6),
            "successful_outcomes": succ, "failed_outcomes": fail, "human_escalations": esc,
            "p50_latency_ms": round(p50 * rng.uniform(0.92, 1.08)), "p95_latency_ms": round(p50 * rng.uniform(2.2, 2.8)), "error_rate": round(err, 6),
            "tool_call_count": tcalls, "tool_failure_rate": round(rng.uniform(0.002, 0.012), 6),
            "eval_suite_id": f"EVAL-{aid}", "eval_suite_version": f"1.{n % 4}.{(t // 30)}", "eval_score": round(score, 6), "pass_threshold": thr,
            "regression_flag": score < thr, "eval_run": runs,
            "policy_denies": denies, "guardrail_hits": rng.choice([0, 1, 1, 2, 3]), "injection_flags": inj,
            "kpi_name": kpi_name, "kpi_value": round(kv, 4), "kpi_target": kpi_target}))
    return recs, {"preset": preset, "pass_threshold": thr, "kpi_name": kpi_name, "kpi_target": kpi_target}


def _sdk(aid, host):
    mn = C.PLATFORM_MIN_SDK[host]; a, b, c = _ver(mn)
    if aid == "A005": return f"{a}.{b - 1}.4"                          # below the minimum
    if aid == "A004": return mn                                       # exactly at the minimum (boundary)
    return f"{a}.{b + 1 + _num(aid) % 3}.{_num(aid) % 5}"       # above


def seed_agent(s: Store, aid: str, *, profile: str | None = None, event=True):
    """Create telemetry, budget and version lineage for one agent (idempotent replace). profile='healthy' = no designed anomaly."""
    a = s.data("agent", aid)
    host = a.get("host_platform", "PLT-SAP")
    recs, par = generate(aid, a.get("technology", "SAP"), host, profile=profile)
    total30 = sum(r["total_cost_usd"] for r in recs)                  # 90-day total -> monthly run-rate
    monthly = total30 / len(recs) * 30
    ratio = {"A010": 0.8, "A001": 1.8}.get(aid, 1.5) if profile is None else 1.5
    budget = max(50, round(monthly * ratio / 50) * 50)
    cpo = sum(r["total_cost_usd"] for r in recs) / max(1, sum(r["successful_outcomes"] for r in recs))
    cpo_target = round(cpo * (0.6 if profile is None and aid == "A010" else 1.25), 4)
    versions = sorted(s.list("agent_version", agent_id=aid), key=lambda v: v["version"])
    sdk = _sdk(aid, host)
    lineage = [{"agent_version": v["id"], "version": v["version"], "sdk_version": sdk if v["version"] == versions[-1]["version"] else "0.9.0",
                "model_preset": par["preset"], "prompt_version": v.get("prompt_version", f"prompt-{aid}-{v['version']}"), "tool_schema_version": f"tools-{1 + _num(aid) % 3}.0"}
               for v in versions] or [{"agent_version": None, "version": "-", "sdk_version": sdk, "model_preset": par["preset"], "prompt_version": f"prompt-{aid}-V1", "tool_schema_version": "tools-1.0"}]
    ops = {"id": aid, "monthly_budget_usd": budget, "alert_threshold_pct": 80, "cost_per_outcome_target_usd": cpo_target,
           "open_security_findings": 1 if (profile is None and aid == "A003") else 0, "eval_suite_id": f"EVAL-{aid}", "pass_threshold": par["pass_threshold"],
           "kpi_name": par["kpi_name"], "kpi_target": par["kpi_target"], "sdk_version": sdk, "model_preset": par["preset"], "lineage": lineage,
           "host_platform": host, "designed_behaviour": C.DESIGNED.get(aid) if profile is None else "healthy synthetic profile", "evidence_class": C.EVIDENCE_CLASS}
    s.put("ops_telemetry", aid, {"id": aid, "days": recs, "seed": C.SEED, "as_of": C.AS_OF, "sources": C.SOURCES, "evidence_class": C.EVIDENCE_CLASS}) if not s.get("ops_telemetry", aid) \
        else s.update("ops_telemetry", aid, days=recs)
    s.put("ops_agent", aid, ops) if not s.get("ops_agent", aid) else s.update("ops_agent", aid, **ops)
    if event:
        s.event(actor="ops-seed", resource=aid, action="TELEMETRY_SEEDED", klass=C.EVIDENCE_CLASS,
                extra={"days": len(recs), "seed": C.SEED, "budget_usd": budget, "note": "synthetic fixture; no live source connected"})
    return ops


def seed(s: Store):
    """Seed config, model catalogue, and 90 days of telemetry for every agent."""
    if not s.get("ops_config", "active"):
        s.put("ops_config", "active", {"id": "active", "version": C.CONFIG_VERSION, "thresholds": dict(C.DEFAULTS), "history": [], "evidence_class": C.EVIDENCE_CLASS})
    s.put("ops_catalogue", "active", {"id": "active", "presets": C.MODEL_CATALOGUE, "platform_min_sdk": C.PLATFORM_MIN_SDK, "evidence_class": C.EVIDENCE_CLASS}) \
        if not s.get("ops_catalogue", "active") else None
    for a in s.list("agent"):
        seed_agent(s, a["id"], event=False)
    s.event(actor="ops-seed", action="TELEMETRY_SEEDED", klass=C.EVIDENCE_CLASS,
            extra={"agents": len(s.list("agent")), "days": C.DAYS, "seed": C.SEED, "as_of": C.AS_OF, "thresholds": dict(C.DEFAULTS), "note": "synthetic fixture; no Amplitude/Portkey/AWS/Datadog/Confident AI connection"})


def records(s: Store, aid: str) -> list[dict]:
    o = s.get("ops_telemetry", aid)
    return o["data"]["days"] if o else []


def ops(s: Store, aid: str) -> dict | None:
    o = s.get("ops_agent", aid)
    return o["data"] if o else None

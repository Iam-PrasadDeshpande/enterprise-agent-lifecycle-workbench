"""Signal-driven lifecycle rules (deterministic, server-side). Signals are RECOMMENDATIONS with evidence: they never change lifecycle
state. The only coupling to the state machine is the existing PILOT->PRODUCTION transition, which additionally requires PROMOTION_READY
(in addition to the four human gates; nothing is weakened). All thresholds live in ops_config.py (defaults) / the `ops_config` object."""
from __future__ import annotations
import hashlib
from datetime import date, timedelta
from . import ops_config as C, telemetry as T, depgraph as dg
from .domain import Denied
from .lifecycle import has_role, klass
from .store import Store, canon

TYPES = ["PROMOTION_READY", "PROMOTION_BLOCKED", "DEPRECATION_CANDIDATE", "MODEL_EOL", "SDK_UPGRADE_REQUIRED", "BUDGET_ALERT", "SAFETY_REVIEW"]
NOTE = "Recommendation only: no lifecycle state is changed by a signal; the human gate path (roles + gates) stays required."


# ---------------------------------------------------------------- config
def config(s: Store) -> dict:
    o = s.get("ops_config", "active")
    return {**C.DEFAULTS, **(o["data"]["thresholds"] if o else {})}


def config_version(s: Store) -> str:
    o = s.get("ops_config", "active")
    return f"{C.CONFIG_VERSION}.r{len(o['data']['history'])}" if o else C.CONFIG_VERSION


def set_threshold(s: Store, actor: dict, key: str, value) -> dict:
    if not has_role(actor, "CHANGE_APPROVER"):
        raise Denied("UNAUTHORIZED_THRESHOLD_CHANGE", "changing a lifecycle-signal threshold requires CHANGE_APPROVER")
    if key not in C.THRESHOLDS:
        raise Denied("UNKNOWN_THRESHOLD", key)
    _d, typ, lo, hi, _t = C.THRESHOLDS[key]
    try:
        v = typ(value)
    except (TypeError, ValueError):
        raise Denied("BAD_THRESHOLD_VALUE", f"{key} must be {typ.__name__}")
    if not (lo <= v <= hi):
        raise Denied("BAD_THRESHOLD_VALUE", f"{key} must be within [{lo}, {hi}]")
    with s.tx():
        o = s.data("ops_config", "active"); old = o["thresholds"].get(key, C.DEFAULTS[key])
        o["thresholds"][key] = v
        o["history"].append({"key": key, "from": old, "to": v, "by": actor["name"], "at": s.now().isoformat()})
        s.put("ops_config", "active", o)
        s.event(actor=actor["name"], role="CHANGE_APPROVER", resource="ops_config", action="OPS_THRESHOLD_CHANGED", before={key: old}, after={key: v},
                klass=C.EVIDENCE_CLASS, extra={"config_version": config_version(s), "note": "changing a threshold changes future signals and the PILOT->PRODUCTION gate; DEMO persona approval"})
    return {"key": key, "from": old, "to": v, "config_version": config_version(s)}


# ---------------------------------------------------------------- small pure helpers (unit-tested with hand-made series)
def trailing_run(vals) -> int:
    n = 0
    for v in reversed(list(vals)):
        if not v: break
        n += 1
    return n


def _crit(name, ok, observed, required): return {"criterion": name, "passed": bool(ok), "observed": observed, "required": required}


def promotion_assessment(rec, ops, cfg) -> dict:
    """PROMOTION_READY / PROMOTION_BLOCKED evaluation over a record list (oldest first). `security_findings_open` comes from ops."""
    if not rec:
        return {"ready": False, "criteria": [_crit("telemetry available", False, "none", "synthetic telemetry for this agent")], "blocked_by": ["telemetry available"]}
    n = cfg["promotion_runs"]; runs = [r for r in rec if r["eval_run"]][-n:]
    c = [_crit(f"eval_score >= pass_threshold on the last {n} consecutive suite runs", len(runs) == n and all(r["eval_score"] >= r["pass_threshold"] for r in runs),
               [round(r["eval_score"], 3) for r in runs], f">= {runs[-1]['pass_threshold'] if runs else '?'} on {n} runs")]
    w = rec[-7:]; inv = sum(r["invocations"] for r in w)
    err = sum(r["error_rate"] * r["invocations"] for r in w) / inv if inv else 1.0
    c.append(_crit("error_rate <= limit (7-day, invocation-weighted)", err <= cfg["promotion_max_error_rate"], round(err, 4), f"<= {cfg['promotion_max_error_rate']}"))
    w = rec[-cfg["promotion_cost_window_days"]:]; succ = sum(r["successful_outcomes"] for r in w)
    cpo = sum(r["total_cost_usd"] for r in w) / succ if succ else None
    c.append(_crit("cost_per_successful_outcome <= target", cpo is not None and cpo <= ops["cost_per_outcome_target_usd"], None if cpo is None else round(cpo, 4), f"<= {ops['cost_per_outcome_target_usd']}"))
    c.append(_crit("no open security finding above limit", ops["open_security_findings"] <= cfg["promotion_max_open_security_findings"], ops["open_security_findings"], f"<= {cfg['promotion_max_open_security_findings']}"))
    return {"ready": all(x["passed"] for x in c), "criteria": c, "blocked_by": [x["criterion"] for x in c if not x["passed"]]}


def _complete_months(rec, k):
    """The last k calendar months fully covered by the records (oldest first): [(YYYY-MM, total_cost)]."""
    if not rec: return []
    first, last = date.fromisoformat(rec[0]["date"]), date.fromisoformat(rec[-1]["date"])
    by = {}
    for r in rec: by[r["date"][:7]] = by.get(r["date"][:7], 0) + r["total_cost_usd"]
    out = []; y, m = last.year, last.month
    for _ in range(14):
        ms = date(y, m, 1); me = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        if ms >= first and me <= last: out.append((f"{y:04d}-{m:02d}", by.get(f"{y:04d}-{m:02d}", 0.0)))
        m -= 1
        if m == 0: y, m = y - 1, 12
        if len(out) == k: break
    return list(reversed(out))


def deprecation_reasons(rec, ops, cfg) -> list[dict]:
    out = []
    if not rec: return out
    x, nd = cfg["dep_low_usage_per_day"], cfg["dep_low_usage_days"]
    run = trailing_run(r["invocations"] < x for r in rec)
    if run >= nd: out.append({"rule": "USAGE", "observed": f"{run} consecutive days with invocations < {x}", "threshold": f"{nd} days"})
    k = cfg["dep_cost_over_budget_months"]; mo = _complete_months(rec, k)
    if len(mo) == k and all(c > ops["monthly_budget_usd"] for _m, c in mo):
        out.append({"rule": "COST", "observed": ", ".join(f"{m}: ${c:,.0f}" for m, c in mo), "threshold": f"> budget ${ops['monthly_budget_usd']:,} for {k} consecutive months"})
    run = trailing_run(r["regression_flag"] for r in rec)
    if run >= cfg["dep_regression_days"]: out.append({"rule": "QUALITY", "observed": f"regression_flag for {run} consecutive days", "threshold": f"{cfg['dep_regression_days']} days"})
    run = trailing_run(r["kpi_value"] < r["kpi_target"] for r in rec)
    if run >= cfg["dep_kpi_below_days"]: out.append({"rule": "VALUE", "observed": f"{ops['kpi_name']} below target for {run} consecutive days", "threshold": f"{cfg['dep_kpi_below_days']} days"})
    return out


def budget_state(rec, ops, cfg) -> dict:
    if not rec: return {"alert": False}
    last = date.fromisoformat(rec[-1]["date"]); budget = ops["monthly_budget_usd"]; lim = budget * ops["alert_threshold_pct"] / 100
    if last.day < cfg["budget_early_month_days"]:
        basis, cost = "trailing 30 days (early-month rule)", sum(r["total_cost_usd"] for r in rec[-30:])
    else:
        basis, cost = "month-to-date", sum(r["total_cost_usd"] for r in rec if r["date"][:7] == rec[-1]["date"][:7])
    return {"alert": cost >= lim, "cost": round(cost, 2), "basis": basis, "pct_of_budget": round(100 * cost / budget, 1), "limit": round(lim, 2), "budget": budget}


def safety_state(rec, cfg) -> dict:
    w = rec[-cfg["safety_window_days"]:]
    d, i = sum(r["policy_denies"] for r in w), sum(r["injection_flags"] for r in w)
    return {"alert": d > cfg["safety_policy_denies_max"] or i > cfg["safety_injection_flags_max"], "policy_denies": d, "injection_flags": i, "window_days": len(w)}


def sdk_below(sdk, minimum) -> bool: return T._ver(sdk) < T._ver(minimum)


# ---------------------------------------------------------------- evaluation
def _sig(typ, agent, severity, rec_text, reasons, evidence, as_of, cfgv):
    return {"id": f"SIG-{agent}-{typ}", "type": typ, "agent": agent, "severity": severity, "recommendation": rec_text, "reasons": reasons, "evidence": evidence,
            "as_of": as_of, "config_version": cfgv, "evidence_class": C.EVIDENCE_CLASS, "state_change": "NONE", "note": NOTE}


def agent_assessment(s: Store, aid: str) -> dict:
    """Everything the rules know about one agent (pure read)."""
    cfg = config(s); rec = T.records(s, aid); ops = T.ops(s, aid); a = s.data("agent", aid)
    if not ops: return {"agent": aid, "telemetry": False, "promotion": promotion_assessment([], {}, cfg), "deprecation": [], "budget": {"alert": False}, "safety": {"alert": False}}
    return {"agent": aid, "telemetry": bool(rec), "state": a["lifecycle_state"], "as_of": rec[-1]["date"] if rec else None,
            "promotion": promotion_assessment(rec, ops, cfg), "deprecation": deprecation_reasons(rec, ops, cfg), "budget": budget_state(rec, ops, cfg),
            "safety": safety_state(rec, cfg) if rec else {"alert": False}, "sdk": {"agent": ops["sdk_version"], "minimum": C.PLATFORM_MIN_SDK[ops["host_platform"]]}}


def compute_agent(s: Store, aid: str) -> list[dict]:
    """Typed signals for one agent (pure; never writes)."""
    ag = s.data("agent", aid)
    if ag["lifecycle_state"] == "RETIRED": return []
    ops = T.ops(s, aid); cfgv = config_version(s)
    if not ops: return []
    A = agent_assessment(s, aid); as_of = A["as_of"]; out = []
    if ag["lifecycle_state"] == "PILOT":
        p = A["promotion"]
        out.append(_sig("PROMOTION_READY" if p["ready"] else "PROMOTION_BLOCKED", aid, "INFO" if p["ready"] else "WARN",
                        "Eligible to request PILOT->PRODUCTION through the four human gates" if p["ready"] else "Do not promote: " + "; ".join(p["blocked_by"]),
                        p["blocked_by"], p["criteria"], as_of, cfgv))
    if ag["lifecycle_state"] == "PRODUCTION" and A["deprecation"]:
        out.append(_sig("DEPRECATION_CANDIDATE", aid, "WARN", "Consider proposing PRODUCTION->DEPRECATED (business owner decision)",
                        [f"{d['rule']}: {d['observed']}" for d in A["deprecation"]], A["deprecation"], as_of, cfgv))
    if A["sdk"] and sdk_below(A["sdk"]["agent"], A["sdk"]["minimum"]):
        out.append(_sig("SDK_UPGRADE_REQUIRED", aid, "WARN", f"Upgrade the agent SDK to >= {A['sdk']['minimum']}", [f"sdk {A['sdk']['agent']} < platform minimum {A['sdk']['minimum']}"], A["sdk"], as_of, cfgv))
    if A["budget"]["alert"]:
        b = A["budget"]
        out.append(_sig("BUDGET_ALERT", aid, "WARN", "Review spend with the business owner", [f"{b['basis']}: ${b['cost']:,.0f} = {b['pct_of_budget']}% of ${b['budget']:,} budget (alert at {T.ops(s, aid)['alert_threshold_pct']}%)"], b, as_of, cfgv))
    if A["safety"]["alert"]:
        sf = A["safety"]
        out.append(_sig("SAFETY_REVIEW", aid, "HIGH", "Security reviewer to review guardrail / policy-deny pattern", [f"{sf['policy_denies']} policy denies, {sf['injection_flags']} injection flags in {sf['window_days']} days"], sf, as_of, cfgv))
    return out


def compute_eol(s: Store) -> list[dict]:
    """MODEL_EOL: one 're-validate on new preset' task per dependent agent, found through the dependency graph (consumers of the preset's component)."""
    cfg = config(s); cfgv = config_version(s); out = []
    cat = s.data("ops_catalogue", "active")["presets"] if s.get("ops_catalogue", "active") else C.MODEL_CATALOGUE
    ref = date.fromisoformat(C.AS_OF)
    for preset, m in sorted(cat.items()):
        days = (date.fromisoformat(m["eol"]) - ref).days
        if days > cfg["eol_horizon_days"]: continue
        deps = sorted({x for x in (dg.owner_agent(s, c) or c for c in dg.direct_consumers(s, m["component"])) if s.get("agent", x) and s.data("agent", x)["lifecycle_state"] != "RETIRED"})
        for a in deps:
            ops = T.ops(s, a)
            if ops and ops["model_preset"] != preset: continue            # only agents actually bound to the preset
            out.append(_sig("MODEL_EOL", a, "HIGH" if days <= 30 else "WARN", f"Task: re-validate {a} on a replacement for preset {preset} before {m['eol']}",
                            [f"preset {preset} ({m['provider']}) reaches end-of-life on {m['eol']} = in {days} days (horizon {cfg['eol_horizon_days']} days)"],
                            {"preset": preset, "eol": m["eol"], "days_to_eol": days, "component": m["component"], "dependents_via_dependency_graph": deps}, C.AS_OF, cfgv))
    return out


def compute_all(s: Store) -> list[dict]:
    out = []
    for a in sorted(s.list("agent"), key=lambda x: x["id"]): out += compute_agent(s, a["id"])
    eol = compute_eol(s)
    return sorted(out + eol, key=lambda x: (x["agent"], x["type"]))


def digest(sigs) -> str: return hashlib.sha256(canon([(x["id"], x["reasons"], x["config_version"]) for x in sigs]).encode()).hexdigest()


def evaluate(s: Store, agent: str | None = None, *, record=True) -> list[dict]:
    """Evaluate (portfolio or one agent) and write ONE hash-chained SYNTHETIC_FIXTURE event when the outcome differs from the last recorded one."""
    sigs = [x for x in compute_all(s) if agent in (None, x["agent"])]
    if record:
        scope = agent or "PORTFOLIO"; d = digest(sigs); k = f"ops_sig_digest:{scope}"
        if s.meta(k) != d:
            s.set_meta(k, d)
            by = {}
            for x in sigs: by[x["type"]] = by.get(x["type"], 0) + 1
            s.event(actor="ops-rules-engine", resource=scope, action="SIGNALS_EVALUATED", klass=C.EVIDENCE_CLASS,
                    extra={"signals": by, "digest": d, "config_version": config_version(s), "thresholds": config(s), "as_of": C.AS_OF, "state_change": "NONE",
                           "items": [{"agent": x["agent"], "type": x["type"], "reasons": x["reasons"]} for x in sigs][:60]})
    return sigs


# ---------------------------------------------------------------- the one coupling to the state machine
def promotion_gate(s: Store, agent_id: str, actor: dict):
    """Called by lifecycle.transition for PILOT->PRODUCTION after the four human gates. Raises PROMOTION_BLOCKED (with reasons) or records the READY check."""
    A = agent_assessment(s, agent_id); p = A["promotion"]
    if not p["ready"]:
        raise Denied("PROMOTION_BLOCKED", "; ".join(p["blocked_by"]))
    s.event(actor=actor["name"], resource=agent_id, action="PROMOTION_SIGNAL_CHECK", result="PROMOTION_READY", klass=C.EVIDENCE_CLASS,
            extra={"criteria": p["criteria"], "config_version": config_version(s), "as_of": A["as_of"]})

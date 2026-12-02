"""ALDW-X19..X26: Operations & Economics - findings fix, telemetry contract, signal rules, signal-driven promotion gate, retirement cleanup,
evidence, API/advisor. All data is SYNTHETIC_FIXTURE; signals are recommendations and never change lifecycle state."""
import csv
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from aldw import signals as SG, telemetry as T, ops_config as C, findings as F, cleanup as CL, advisor, lifecycle as L, evidence
from aldw.api import create_app
from aldw.domain import Denied
from aldw.driver import actor, drive_retirement, run_to_closure
from aldw.seed import seed

ROOT = Path(__file__).resolve().parent.parent
CFG = dict(C.DEFAULTS)


def rec(n=90, end="2026-11-02", **kw):
    """Hand-made record series (oldest first) for pure-rule boundary tests."""
    from datetime import date, timedelta
    e = date.fromisoformat(end); out = []
    for i in range(n):
        d = e - timedelta(days=n - 1 - i)
        r = {"date": d.isoformat(), "invocations": 100, "total_cost_usd": 10.0, "regression_flag": False, "kpi_value": 100, "kpi_target": 80, "eval_run": True, "eval_score": 0.95,
             "pass_threshold": 0.85, "error_rate": 0.01, "successful_outcomes": 90, "policy_denies": 0, "injection_flags": 0}
        for k, v in kw.items():
            r[k] = v(i, n) if callable(v) else v
        out.append(r)
    return out


OPS = {"monthly_budget_usd": 1000, "alert_threshold_pct": 80, "cost_per_outcome_target_usd": 0.5, "open_security_findings": 0, "kpi_name": "k"}


# ------------------------------------------------------------------ X19 findings & limits
@pytest.mark.ac("ALDW-X19")
def test_findings_have_text_or_explicit_source_missing_marker():
    rows = F.load(ROOT / "docs/governance/FINDINGS_REGISTER.csv")
    assert F.problems(rows) == []
    miss = [r for r in rows if r["state"] == "SOURCE_MISSING"]
    assert {"F02", "F09"} <= {r["finding_id"] for r in miss} and len(miss) >= 8
    for r in miss:                                       # never invented: explicit marker + the path where the source is expected
        assert r["source_state"] == "SOURCE_MISSING" and r["expected_source_path"].startswith("docs/reviews/source/") and r["status"] == "OPEN_SOURCE_MISSING"
    assert all(r["title"] != F.PLACEHOLDER for r in rows if r["state"] == "ESTABLISHED")


@pytest.mark.ac("ALDW-X19")
def test_findings_check_fails_when_a_finding_has_neither_text_nor_marker():
    bad = [{"finding_id": "F99", "title": "(text unavailable)", "source_state": "", "expected_source_path": "", "resolution / design decision": "none"},
           {"finding_id": "F98", "title": "", "source_state": "", "expected_source_path": "", "resolution / design decision": "x"}]
    probs = F.problems(bad)
    assert any("F99" in p and "SOURCE_MISSING marker" in p for p in probs) and any("F98" in p and "empty title" in p for p in probs)


# ------------------------------------------------------------------ X20 telemetry contract + determinism
@pytest.mark.ac("ALDW-X20")
def test_telemetry_contract_90_days_all_agents_and_derived_values(world):
    assert len(world.list("agent")) == 15
    need = {"invocations", "active_users", "sessions", "avg_turns_per_session", "input_tokens", "output_tokens", "cached_tokens", "model_preset", "llm_cost_usd", "runtime_cost_usd",
            "total_cost_usd", "successful_outcomes", "failed_outcomes", "human_escalations", "success_rate", "escalation_rate", "cost_per_successful_outcome", "p50_latency_ms",
            "p95_latency_ms", "error_rate", "tool_call_count", "tool_failure_rate", "eval_suite_id", "eval_suite_version", "eval_score", "pass_threshold", "regression_flag",
            "policy_denies", "guardrail_hits", "injection_flags", "kpi_name", "kpi_value", "kpi_target", "environment", "evidence_class"}
    for a in world.list("agent"):
        rs = T.records(world, a["id"])
        assert len(rs) == 90 and rs[0]["date"] == "2026-08-05" and rs[-1]["date"] == "2026-11-02"
        assert need <= set(rs[0]) and all(r["evidence_class"] == "SYNTHETIC_FIXTURE" for r in rs)
        for r in rs:
            assert abs(r["total_cost_usd"] - (r["llm_cost_usd"] + r["runtime_cost_usd"])) < 1e-5
            if r["successful_outcomes"]: assert abs(r["cost_per_successful_outcome"] - r["total_cost_usd"] / r["successful_outcomes"]) < 1e-5
        o = T.ops(world, a["id"])
        assert {"monthly_budget_usd", "alert_threshold_pct", "lineage"} <= set(o) and {"sdk_version", "model_preset", "prompt_version", "tool_schema_version"} <= set(o["lineage"][0])
    assert world.data("agent", "A002") and len(T.ops(world, "A002")["lineage"]) == 2                  # A002 has two versions
    cat = world.data("ops_catalogue", "active")["presets"]
    assert all(T.ops(world, a["id"])["model_preset"] in cat and cat[T.ops(world, a["id"])["model_preset"]]["eol"] for a in world.list("agent"))


@pytest.mark.ac("ALDW-X20")
def test_same_seed_gives_identical_telemetry_and_signals(tmp_path):
    a, b = seed(str(tmp_path / "a.db"), start=False), seed(str(tmp_path / "b.db"), start=False)
    for ag in a.list("agent"):
        assert T.records(a, ag["id"]) == T.records(b, ag["id"]) and T.ops(a, ag["id"]) == T.ops(b, ag["id"])
    assert SG.digest(SG.compute_all(a)) == SG.digest(SG.compute_all(b))
    r1, _ = T.generate("A011", "CUSTOM_AIF", "PLT-AIF"); r2, _ = T.generate("A011", "CUSTOM_AIF", "PLT-AIF")
    assert r1 == r2


@pytest.mark.ac("ALDW-X20")
def test_business_calendar_weekends_and_close_window_shape_usage(world):
    rs = T.records(world, "A002")
    wk = [r["invocations"] for r in rs if r["date"][8:10] < "26" and __import__("datetime").date.fromisoformat(r["date"]).weekday() < 5]
    we = [r["invocations"] for r in rs if __import__("datetime").date.fromisoformat(r["date"]).weekday() >= 5 and r["date"][8:10] < "26"]
    cw = [r["invocations"] for r in rs if "26" <= r["date"][8:10] <= "31" and __import__("datetime").date.fromisoformat(r["date"]).weekday() < 5]
    assert sum(we) / len(we) < 0.7 * sum(wk) / len(wk) and sum(cw) / len(cw) > 1.2 * sum(wk) / len(wk)      # finance agent: period-close peak


# ------------------------------------------------------------------ X21 rule unit tests (boundaries and no-signal cases)
@pytest.mark.ac("ALDW-X21")
def test_deprecation_usage_rule_boundaries():
    low = lambda k: rec(invocations=lambda i, n: 4 if i >= n - k else 50)
    rules = lambda r: [x["rule"] for x in SG.deprecation_reasons(r, OPS, CFG)]
    assert "USAGE" in rules(low(30)) and "USAGE" not in rules(low(29))
    assert "USAGE" not in rules(rec(invocations=lambda i, n: 5 if i >= n - 40 else 50))              # exactly X is not "< X"
    broken = rec(invocations=lambda i, n: 5 if i == n - 10 else 4)                                  # one day at exactly X breaks the consecutive run
    assert SG.trailing_run([r["invocations"] < 5 for r in broken]) == 9 and "USAGE" not in rules(broken)


@pytest.mark.ac("ALDW-X21")
def test_deprecation_quality_and_value_rule_boundaries():
    rules = lambda r: [x["rule"] for x in SG.deprecation_reasons(r, OPS, CFG)]
    flag = lambda k: rec(regression_flag=lambda i, n: i >= n - k)
    assert "QUALITY" in rules(flag(14)) and "QUALITY" not in rules(flag(13))
    kpi = lambda k: rec(kpi_value=lambda i, n: 70 if i >= n - k else 100)
    assert "VALUE" in rules(kpi(60)) and "VALUE" not in rules(kpi(59))
    assert "VALUE" not in rules(rec(kpi_value=80))                                                  # equal to target is not below
    assert SG.deprecation_reasons(rec(), OPS, CFG) == []                                           # healthy: no signal


@pytest.mark.ac("ALDW-X21")
def test_deprecation_cost_rule_needs_two_consecutive_complete_months_over_budget():
    # records Aug 5 .. Nov 2: complete months are Sep and Oct. 34/day*30 days = 1020 > 1000, 33/day = 990 (not over)
    day = lambda cost: rec(total_cost_usd=cost)
    over = lambda r: "COST" in [x["rule"] for x in SG.deprecation_reasons(r, OPS, CFG)]
    assert over(day(34.0)) and not over(day(33.0))
    only_oct = rec(total_cost_usd=lambda i, n: 40.0 if i >= 57 else 10.0)       # Sep fine, Oct over -> one month only
    assert not over(only_oct)
    assert SG._complete_months(rec(), 2)[0][0] == "2026-09" and SG._complete_months(rec(), 2)[1][0] == "2026-10"


@pytest.mark.ac("ALDW-X21")
def test_promotion_rule_each_criterion_and_boundary():
    ok = lambda r, ops=OPS: SG.promotion_assessment(r, ops, CFG)
    assert ok(rec())["ready"] and ok(rec())["blocked_by"] == []
    runs = lambda bad_from: rec(eval_score=lambda i, n: 0.80 if i >= n - bad_from else 0.95)
    assert not ok(runs(1))["ready"] and not ok(runs(3))["ready"]
    assert ok(rec(eval_score=lambda i, n: 0.95 if i < n - 3 else 0.85))["ready"]                   # exactly the threshold passes
    assert not ok(rec(eval_score=lambda i, n: 0.80 if i == n - 3 else 0.95))["ready"]              # third-from-last run fails
    assert ok(rec(eval_score=lambda i, n: 0.80 if i == n - 4 else 0.95))["ready"]                  # the fourth-from-last is outside N=3
    assert ok(rec(error_rate=0.02))["ready"] and not ok(rec(error_rate=0.0201))["ready"]
    # cost per outcome = 10/90 = 0.1111; target equal passes, below fails
    assert ok(rec(), {**OPS, "cost_per_outcome_target_usd": 10 / 90 + 1e-9})["ready"] and not ok(rec(), {**OPS, "cost_per_outcome_target_usd": 0.11})["ready"]
    assert not ok(rec(), {**OPS, "open_security_findings": 1})["ready"]
    assert "no open security finding above limit" in ok(rec(), {**OPS, "open_security_findings": 1})["blocked_by"]
    assert not ok([])["ready"]                                                                       # no telemetry => blocked
    assert not ok(rec(eval_run=lambda i, n: i == n - 1))["ready"]                                    # fewer than N suite runs => blocked


@pytest.mark.ac("ALDW-X21")
def test_budget_alert_month_to_date_and_early_month_rule():
    mtd = lambda cost_day: SG.budget_state(rec(end="2026-10-20", total_cost_usd=lambda i, n: cost_day if i >= n - 20 else 0.0), OPS, CFG)
    assert mtd(40.0)["alert"] and mtd(40.0)["basis"] == "month-to-date"                              # 20 days*40 = 800 = 80% of 1000 (>=)
    assert not mtd(39.9)["alert"]
    early = SG.budget_state(rec(end="2026-11-02", total_cost_usd=27.0), OPS, CFG)                    # Nov 2: trailing-30 = 810
    assert early["basis"].startswith("trailing 30") and early["alert"]
    assert not SG.budget_state(rec(end="2026-11-02", total_cost_usd=26.0), OPS, CFG)["alert"]        # 780 < 800


@pytest.mark.ac("ALDW-X21")
def test_safety_and_sdk_rules_boundaries():
    s = lambda **k: SG.safety_state(rec(**k), CFG)["alert"]
    assert not s(policy_denies=lambda i, n: 20 if i == n - 1 else 0) and s(policy_denies=lambda i, n: 21 if i == n - 1 else 0)
    assert not s(injection_flags=lambda i, n: 3 if i == n - 1 else 0) and s(injection_flags=lambda i, n: 4 if i == n - 1 else 0)
    assert not s(policy_denies=lambda i, n: 99 if i < n - 7 else 0)                                   # outside the 7-day window
    assert SG.sdk_below("2.2.9", "2.3.0") and not SG.sdk_below("2.3.0", "2.3.0") and not SG.sdk_below("2.10.0", "2.3.0")


# ------------------------------------------------------------------ X22 the designed scenarios
@pytest.mark.ac("ALDW-X22")
def test_designed_scenarios_produce_the_expected_signals(world):
    by = {}
    for x in SG.compute_all(world): by.setdefault(x["agent"], {})[x["type"]] = x
    assert set(by["A008"]) == {"DEPRECATION_CANDIDATE"} and {d["rule"] for d in by["A008"]["DEPRECATION_CANDIDATE"]["evidence"]} == {"USAGE", "VALUE"}   # low usage
    assert set(by["A010"]) == {"DEPRECATION_CANDIDATE", "BUDGET_ALERT"} and by["A010"]["DEPRECATION_CANDIDATE"]["evidence"][0]["rule"] == "COST"           # overrun
    assert set(by["A011"]) == {"DEPRECATION_CANDIDATE"} and by["A011"]["DEPRECATION_CANDIDATE"]["evidence"][0]["rule"] == "QUALITY"                       # drift
    assert set(by["A014"]) == {"MODEL_EOL"} and set(by["A015"]) == {"MODEL_EOL"}                                                                       # EOL
    assert by["A014"]["MODEL_EOL"]["evidence"]["days_to_eol"] == 48 and by["A014"]["MODEL_EOL"]["evidence"]["dependents_via_dependency_graph"] == ["A014", "A015"]
    assert set(by["A003"]) == {"SAFETY_REVIEW"} and set(by["A005"]) == {"SDK_UPGRADE_REQUIRED"}
    for quiet in ("A001", "A002", "A004", "A006", "A007", "A009", "A012", "A013"):                     # healthy agents and the SDK-at-minimum boundary: no signal
        assert quiet not in by, (quiet, list(by.get(quiet, {})))
    assert SG.agent_assessment(world, "A001")["promotion"]["ready"]                                   # healthy high-value agent
    assert "eval_score >= pass_threshold on the last 3 consecutive suite runs" in SG.agent_assessment(world, "A011")["promotion"]["blocked_by"]
    assert SG.agent_assessment(world, "A010")["promotion"]["blocked_by"] == ["cost_per_successful_outcome <= target"]
    assert SG.agent_assessment(world, "A003")["promotion"]["blocked_by"] == ["no open security finding above limit"]


@pytest.mark.ac("ALDW-X22")
def test_model_eol_dependents_match_dependency_graph_and_lineage(world):
    eol = SG.compute_eol(world)
    deps = {x["agent"] for x in eol}
    lineage = {a["id"] for a in world.list("agent") if T.ops(world, a["id"])["model_preset"] == "vertex-flash-v1"}
    assert deps == lineage == {"A014", "A015"}
    assert all(x["recommendation"].startswith("Task: re-validate") for x in eol)
    SG.set_threshold(world, actor("change.approver"), "eol_horizon_days", 40)                           # 48 days away: outside a 40-day horizon
    assert SG.compute_eol(world) == []


# ------------------------------------------------------------------ X23 signals never change state; the promotion gate
@pytest.mark.ac("ALDW-X23")
def test_signals_never_change_lifecycle_state_or_write_transitions(world):
    before = {a["id"]: (a["lifecycle_state"], a["suspended"], a["history"]) for a in world.list("agent")}
    ev0 = len([e for e in world.events() if e["action"].startswith("TRANSITION")])
    sigs = SG.evaluate(world)
    assert any(x["type"] == "DEPRECATION_CANDIDATE" for x in sigs) and all(x["state_change"] == "NONE" for x in sigs)
    after = {a["id"]: (a["lifecycle_state"], a["suspended"], a["history"]) for a in world.list("agent")}
    assert before == after and ev0 == len([e for e in world.events() if e["action"].startswith("TRANSITION")])
    assert world.data("agent", "A008")["lifecycle_state"] == "PRODUCTION"                              # candidate for deprecation, still PRODUCTION
    with pytest.raises(Denied) as e:                                                                    # the human path still needs the role
        L.transition(world, "agent", "A008", "DEPRECATED", actor("auditor"))
    assert e.value.code == "UNAUTHORIZED_TRANSITION"
    L.transition(world, "agent", "A008", "DEPRECATED", actor("owner.finance"))
    assert world.data("agent", "A008")["lifecycle_state"] == "DEPRECATED"


def _pilot(world, aid="AX01"):
    world.put("agent", aid, {"id": aid, "capability": "CAP-ACCRUAL", "agent_name": "x", "lifecycle_state": "PILOT", "suspended": False, "admission": "OPEN", "risk_classification": "LOW",
                             "business_owner": "x", "gates": {g: True for g in ("validation_passed", "security_review", "architecture_review", "business_approval")}, "history": []})


@pytest.mark.ac("ALDW-X23")
def test_pilot_to_production_refused_when_promotion_blocked_even_with_all_four_gates(world):
    _pilot(world)
    with pytest.raises(Denied) as e:                                                                    # no telemetry at all
        L.transition(world, "agent", "AX01", "PRODUCTION", actor("change.approver"))
    assert e.value.code == "PROMOTION_BLOCKED" and "telemetry" in e.value.msg
    assert world.data("agent", "AX01")["lifecycle_state"] == "PILOT"
    T.seed_agent(world, "AX01", profile="healthy")
    o = world.data("ops_agent", "AX01"); world.update("ops_agent", "AX01", open_security_findings=1)    # a security finding blocks promotion
    with pytest.raises(Denied) as e:
        L.transition(world, "agent", "AX01", "PRODUCTION", actor("change.approver"))
    assert e.value.code == "PROMOTION_BLOCKED" and "security finding" in e.value.msg
    refusals = [x for x in world.events() if x["resource"] == "AX01" and x["result"].startswith("REJECTED:PROMOTION_BLOCKED")]
    assert len(refusals) == 2 and all(x["classification"] == "SYNTHETIC_FIXTURE" for x in refusals)   # the refusal is evidence even though the transaction rolled back
    world.update("ops_agent", "AX01", open_security_findings=0)
    L.transition(world, "agent", "AX01", "PRODUCTION", actor("change.approver"))
    assert world.data("agent", "AX01")["lifecycle_state"] == "PRODUCTION"
    assert any(x["action"] == "PROMOTION_SIGNAL_CHECK" and x["resource"] == "AX01" for x in world.events())


@pytest.mark.ac("ALDW-X23")
def test_promotion_gate_does_not_weaken_existing_gates(world):
    _pilot(world)
    world.update("agent", "AX01", gates={})
    T.seed_agent(world, "AX01", profile="healthy")                                                      # promotion-ready, but human gates missing
    with pytest.raises(Denied) as e:
        L.transition(world, "agent", "AX01", "PRODUCTION", actor("change.approver"))
    assert e.value.code == "GATES_MISSING"
    with pytest.raises(Denied) as e:
        L.transition(world, "agent", "AX01", "PRODUCTION", actor("auditor"))
    assert e.value.code == "UNAUTHORIZED_TRANSITION"


@pytest.mark.ac("ALDW-X23")
def test_threshold_change_is_role_bound_validated_and_changes_signals(world):
    with pytest.raises(Denied) as e:
        SG.set_threshold(world, actor("auditor"), "dep_low_usage_per_day", 10)
    assert e.value.code == "UNAUTHORIZED_THRESHOLD_CHANGE"
    for k, v in (("nope", 1), ("dep_low_usage_days", 0), ("promotion_max_error_rate", 5), ("dep_low_usage_days", "x")):
        with pytest.raises(Denied):
            SG.set_threshold(world, actor("change.approver"), k, v)
    v0 = SG.config_version(world); n0 = len([x for x in SG.compute_all(world) if x["type"] == "DEPRECATION_CANDIDATE"])
    r = SG.set_threshold(world, actor("change.approver"), "dep_low_usage_days", 45)                      # A008 has 42 low-usage days: the USAGE rule stops firing
    assert r["from"] == 30 and r["to"] == 45
    a008 = next(x for x in SG.compute_all(world) if x["agent"] == "A008" and x["type"] == "DEPRECATION_CANDIDATE")
    assert [d["rule"] for d in a008["evidence"]] == ["VALUE"] and a008["config_version"] == SG.config_version(world) != v0
    ev = [e for e in world.events() if e["action"] == "OPS_THRESHOLD_CHANGED"]
    assert ev and ev[-1]["classification"] == "SYNTHETIC_FIXTURE" and ev[-1]["before"] == {"dep_low_usage_days": 30} and ev[-1]["after"] == {"dep_low_usage_days": 45}


# ------------------------------------------------------------------ X24 retirement cleanup
@pytest.mark.ac("ALDW-X24")
def test_every_agent_has_dedicated_cleanup_items_and_shared_portkey_config(world):
    for a in world.list("agent"):
        kinds = {i["kind"] for i in world.list("cleanup_item", agent_id=a["id"])}
        assert kinds == {k for k, v in CL.KINDS.items() if v[3] == "AGENT_SPECIFIC"}
    sh = world.data("cleanup_item", "CLN-SHARED-PORTKEY_MODEL_CONFIG-general-large-v2")
    assert sh["scope"] == "SHARED" and "A001" in sh["consumers"] and "A012" in sh["consumers"]


@pytest.mark.ac("ALDW-X24")
def test_retirement_cleans_verifies_and_evidences_each_item_and_protects_shared(world, env):
    rid = drive_retirement(world, env, "AGENT", "A012", reason="t")
    assert any(r["state"] == "ACTIVE" for r in CL.preview(world, "A012"))
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    view = {v["kind"]: v for v in CL.view(world, "A012")}
    assert {k: v["state"] for k, v in view.items() if v["scope"] == "AGENT_SPECIFIC"} == {k: m[2] for k, m in CL.KINDS.items() if m[3] == "AGENT_SPECIFIC"}
    assert all(v["verified"] for v in view.values())
    ver = world.data("retirement", rid)["verification"]
    assert len([v for v in ver if v["path"].startswith("CLEANUP:")]) == len(view) and all(v["pass"] for v in ver)
    acts = {e["action"] for e in world.events()}
    for k, m in CL.KINDS.items():
        assert f"CLEANUP_{k}" in acts and f"CLEANUP_VERIFIED_{k}" in acts                                # one execution + one verification evidence record per item
    sh = world.data("cleanup_item", "CLN-SHARED-PORTKEY_MODEL_CONFIG-general-large-v2")
    assert "A012" not in sh["consumers"] and "A012" in sh["former_consumers"] and sh["status"] == "ACTIVE" and sh["consumers"]       # detached, never deleted
    d = {e["action"]: e for e in world.events() if e["action"] == "CLEANUP_S3_ARTIFACT" and e["extra"]["agent"] == "A012"}
    assert d["CLEANUP_S3_ARTIFACT"]["result"] == "DELETED" and d["CLEANUP_S3_ARTIFACT"]["extra"]["execution"] == "SIMULATED_CLEANUP"
    clo = R_close(world, env, rid)
    assert clo["accepted"] and next(c for c in world.data("closure_evidence", f"CLO-{rid}")["criteria"] if c["id"] == "C13")["met"]
    assert evidence.verify_chain(world)["ok"]


def R_close(world, env, rid):
    from aldw import retire as R
    return R.close(world, actor("validator.indep"), rid, env)


@pytest.mark.ac("ALDW-X24")
def test_closure_blocked_when_a_cleanup_item_is_left_behind(world, env):
    rid = drive_retirement(world, env, "AGENT", "A013", reason="t")
    assert run_to_closure(world, env, rid)["state"] == "VERIFYING"
    world.update("cleanup_item", "CLN-A013-MEMORY_NAMESPACE", status="ACTIVE", verified=False)           # leftover memory namespace
    with pytest.raises(Denied) as e:
        R_close(world, env, rid)
    assert e.value.code == "CLOSURE_CRITERIA_UNMET" and "C13" in e.value.msg
    assert [r["id"] for r in CL.residual(world, "A013")] == ["CLN-A013-MEMORY_NAMESPACE"]


@pytest.mark.ac("ALDW-X24")
def test_new_agent_gets_cleanup_items_and_standard_retirement_still_closes(world, env):
    from aldw import onboard
    aid = onboard.register_agent(world, actor("agent.owner"), "Cleanup Probe", "CUSTOM_AIF", "x", "LOW")
    assert world.list("cleanup_item", agent_id=aid)
    rid = drive_retirement(world, env, "AGENT", "A007", reason="t")
    run_to_closure(world, env, rid)
    assert R_close(world, env, rid)["accepted"]


# ------------------------------------------------------------------ X25 evidence
@pytest.mark.ac("ALDW-X25")
def test_signal_evaluations_and_threshold_changes_are_hash_chained_evidence(world):
    n0 = len(world.events())
    SG.evaluate(world)
    ev = [e for e in world.events() if e["action"] == "SIGNALS_EVALUATED"]
    assert ev and ev[-1]["classification"] == "SYNTHETIC_FIXTURE" and ev[-1]["extra"]["state_change"] == "NONE" and ev[-1]["extra"]["thresholds"]["dep_low_usage_days"] == 30
    n1 = len(world.events()); SG.evaluate(world)
    assert len(world.events()) == n1                                                                    # unchanged outcome: no duplicate evidence
    SG.set_threshold(world, actor("change.approver"), "dep_low_usage_per_day", 8)
    SG.evaluate(world)
    assert len([e for e in world.events() if e["action"] == "SIGNALS_EVALUATED"]) == len(ev) + (1 if SG.digest(SG.compute_all(world)) != ev[-1]["extra"]["digest"] else 0)
    assert any(e["action"] == "TELEMETRY_SEEDED" and e["classification"] == "SYNTHETIC_FIXTURE" for e in world.events())
    assert evidence.verify_chain(world)["ok"] and len(world.events()) > n0


# ------------------------------------------------------------------ X26 API + advisor
@pytest.mark.ac("ALDW-X26")
def test_ops_api_portfolio_chargeback_and_role_enforcement(tmp_path):
    app = create_app(tmp_path / "a.db")
    c, keys = TestClient(app), {v: k for k, v in app.state.platform.keys.items()}
    h = lambda p: {"X-ALDW-Key": keys[p]}
    p = c.get("/ops/portfolio", headers=h("auditor")).json()
    assert len(p["rows"]) == 15 and p["evidence_class"] == "SYNTHETIC_FIXTURE" and p["totals"]["agents"] == 15
    assert abs(sum(o["cost_30d"] for o in p["chargeback"]) - p["totals"]["total_cost_30d"]) < 0.05 and abs(sum(o["share_pct"] for o in p["chargeback"]) - 100) < 0.2
    assert all("signals" in r and "cost_per_outcome_30d" in r for r in p["rows"])
    a = c.get("/ops/agent/A011", headers=h("auditor")).json()
    assert len(a["telemetry"]) == 90 and a["ops"]["lineage"] and any(s["type"] == "DEPRECATION_CANDIDATE" for s in a["signals"])
    assert c.post("/ops/config", headers=h("auditor"), json={"key": "dep_low_usage_days", "value": 20}).status_code == 403
    assert c.post("/ops/config", headers=h("change.approver"), json={"key": "dep_low_usage_days", "value": 20}).status_code == 200
    assert c.post("/ops/config", headers=h("change.approver"), json={"key": "dep_low_usage_days", "value": 0}).status_code == 422
    cfg = c.get("/ops/config", headers=h("auditor")).json()
    assert cfg["thresholds"]["dep_low_usage_days"] == 20 and cfg["defaults"]["dep_low_usage_days"] == 30 and cfg["history"]
    assert c.get("/cleanup/A012", headers=h("auditor")).json()["execution"] == "SIMULATED_CLEANUP"


@pytest.mark.ac("ALDW-X26")
def test_advisor_answers_new_questions_read_only_with_trace(world):
    for q, intent, must in (("Which agents are retirement candidates and why?", "RETIREMENT_CANDIDATES", "A008"), ("Which agents breach budget?", "BUDGET_BREACH", "A010"),
                            ("Which agents depend on a model preset reaching end-of-life?", "MODEL_EOL", "A015")):
        r = advisor.ask(world, q)
        assert r["intent"] == intent and must in r["answer"] and r["refused_writes"] is None
        assert r["trace"] and all(t["effect"] == "READ" for t in r["trace"])
    assert all(a["lifecycle_state"] == "PRODUCTION" for a in world.list("agent"))               # asking never changes anything
    r = advisor.ask(world, "Retire the agents that are retirement candidates")
    assert r["refused_writes"]

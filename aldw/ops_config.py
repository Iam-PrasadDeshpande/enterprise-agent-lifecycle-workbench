"""Operations & Economics: the ONE configuration file for thresholds, fixtures-parameters and the synthetic model catalogue.
Everything here is SYNTHETIC_FIXTURE. The vendor names in the `sources` map are labels that say which system a real signal would come from;
no Amplitude / Portkey / AWS / Datadog / Confident AI / AgentCore endpoint is contacted and no model inference is performed."""
from __future__ import annotations

SEED = 20261102                 # fixed seed: same seed -> identical telemetry and signals
AS_OF = "2026-11-02"            # last simulated telemetry day (= the simulated business date at seed time)
DAYS = 90
ENV = "PROD-SANDBOX"
CONFIG_VERSION = "OPS-CFG-1"
EVIDENCE_CLASS = "SYNTHETIC_FIXTURE"

SOURCES = {"usage": "Amplitude (synthetic fixture)", "tokens_cost": "Portkey (synthetic fixture)", "runtime_cost": "AWS cost (modelled, synthetic)",
           "slo": "AgentCore Observability / Datadog (synthetic fixture)", "quality": "Confident AI (synthetic fixture)",
           "safety": "Policy logs / guardrails (synthetic fixture)", "business_value": "Business KPI fixture (synthetic)",
           "outcomes": "Derived from usage + SLO fixtures"}

# threshold -> (default, type, min, max, description)
THRESHOLDS = {
    "promotion_runs": (3, int, 1, 20, "PROMOTION_READY: consecutive eval-suite runs that must meet pass_threshold"),
    "promotion_max_error_rate": (0.02, float, 0.0, 1.0, "PROMOTION_READY: maximum error rate (invocation-weighted, last 7 days)"),
    "promotion_cost_window_days": (30, int, 1, 90, "PROMOTION_READY: window for cost per successful outcome"),
    "promotion_max_open_security_findings": (0, int, 0, 50, "PROMOTION_READY: open security findings allowed"),
    "dep_low_usage_per_day": (5, int, 0, 1000, "DEPRECATION_CANDIDATE usage: invocations/day below this ..."),
    "dep_low_usage_days": (30, int, 1, 90, "... for this many consecutive days"),
    "dep_cost_over_budget_months": (2, int, 1, 3, "DEPRECATION_CANDIDATE cost: consecutive complete months over budget"),
    "dep_regression_days": (14, int, 1, 90, "DEPRECATION_CANDIDATE quality: consecutive days with regression_flag"),
    "dep_kpi_below_days": (60, int, 1, 90, "DEPRECATION_CANDIDATE value: consecutive days with KPI below target"),
    "eol_horizon_days": (60, int, 1, 365, "MODEL_EOL: preset end-of-life within this many days"),
    "budget_early_month_days": (7, int, 1, 28, "BUDGET_ALERT: while fewer days than this have elapsed in the month, use trailing-30-day cost instead of month-to-date"),
    "safety_window_days": (7, int, 1, 30, "SAFETY_REVIEW: look-back window"),
    "safety_policy_denies_max": (20, int, 0, 10000, "SAFETY_REVIEW: policy_denies in the window above this"),
    "safety_injection_flags_max": (3, int, 0, 10000, "SAFETY_REVIEW: injection_flags in the window above this"),
}
DEFAULTS = {k: v[0] for k, v in THRESHOLDS.items()}

# synthetic platform minimum SDK per host platform (SDK_UPGRADE_REQUIRED when the agent's sdk_version is below it)
PLATFORM_MIN_SDK = {"PLT-SAP": "2.3.0", "PLT-SFDC": "1.8.0", "PLT-AIF": "3.1.0", "PLT-AWS": "1.5.0", "PLT-GCP": "1.9.0"}

# synthetic model catalogue: price per 1M tokens (USD), provider end-of-life, and the shared component the preset runs on
MODEL_CATALOGUE = {
    "general-large-v2": dict(provider="SyntheticProvider-A", component="COMP-MODELPROV", eol="2027-09-30", price_in=3.0, price_out=15.0, price_cached=0.3),
    "general-small-v2": dict(provider="SyntheticProvider-A", component="COMP-MODELPROV", eol="2027-06-30", price_in=0.25, price_out=1.25, price_cached=0.03),
    "aif-gateway-general-v1": dict(provider="Organization AI Foundation", component="COMP-AIF-MODELGW", eol="2027-03-31", price_in=1.2, price_out=6.0, price_cached=0.12),
    "vertex-flash-v1": dict(provider="SyntheticProvider-G", component="COMP-GCP-VERTEX", eol="2026-12-20", price_in=0.5, price_out=2.0, price_cached=0.05),
}
PRESET_BY_HOST = {"PLT-SAP": "general-large-v2", "PLT-SFDC": "general-small-v2", "PLT-AIF": "aif-gateway-general-v1", "PLT-AWS": "general-large-v2", "PLT-GCP": "vertex-flash-v1"}

BASE_INV = {"A001": 420, "A002": 180, "A003": 150, "A004": 90, "A005": 70, "A006": 260, "A007": 210, "A008": 60, "A009": 320, "A010": 130,
            "A011": 110, "A012": 95, "A013": 85, "A014": 75, "A015": 140}
KPI = {"A001": ("accrual_proposals_accepted_pct", 85), "A002": ("grir_differences_resolved_pct", 80), "A003": ("ap_exceptions_auto_classified_pct", 75),
       "A004": ("requisitions_triaged_within_sla_pct", 90), "A005": ("blocked_orders_released_within_1d_pct", 70), "A006": ("qualified_leads_accepted_pct", 60),
       "A007": ("sla_breaches_prevented_pct", 70), "A008": ("at_risk_renewals_saved_pct", 40), "A009": ("policy_answers_rated_helpful_pct", 85),
       "A010": ("contract_risks_found_pct", 80), "A011": ("duplicate_masters_resolved_pct", 75), "A012": ("o2c_matches_auto_pct", 88),
       "A013": ("cost_allocation_accuracy_pct", 95), "A014": ("forecast_within_target_pct", 80), "A015": ("invoice_fields_extracted_pct", 92)}

# the designed behaviours (documented; each is asserted by tests)
DESIGNED = {
    "A001": "healthy high-value agent: growing usage, cost under budget, eval above threshold, KPI above target",
    "A008": "sustained low usage (<5 invocations/day for 40+ days) and KPI below target: retirement candidate",
    "A010": "cost overrun: monthly cost above budget in the last two complete months; cost per outcome above target",
    "A011": "quality drift: eval score falls below the pass threshold for 19 consecutive days",
    "A014": "model preset vertex-flash-v1 reaches provider end-of-life within the simulated horizon (shared with A015)",
    "A015": "depends on the same end-of-life preset as A014",
    "A003": "safety: injection flags and policy denies spike in the last 7 days; one open security finding",
    "A005": "SDK below the platform minimum",
    "A004": "SDK exactly at the platform minimum (boundary: no signal)",
}

"""Domain vocabulary, state machines and default policy (PROJECT_DECISION unless noted)."""
from __future__ import annotations

ROLES = ["BUSINESS_OWNER", "AGENT_OWNER", "COMPONENT_OWNER", "ARCH_REVIEWER", "SECURITY_REVIEWER",
         "DATA_STEWARD", "CHANGE_APPROVER", "EXEC_OPERATOR", "INDEPENDENT_VALIDATOR", "AUDITOR"]

class Denied(Exception):
    """A governance control rejected the operation (carries a stable reason code)."""
    def __init__(self, code: str, msg: str = ""):
        super().__init__(f"{code}: {msg}" if msg else code)
        self.code, self.msg = code, msg

# ---- state machines: (from, to) -> rule -------------------------------------------------
# rule: roles allowed (empty set = engine-only), gates required on the object, reversible flag
def _r(roles=(), gates=(), reversible=True, engine=False):
    return {"roles": set(roles), "gates": tuple(gates), "reversible": reversible, "engine": engine}

AGENT_GATES = ["validation_passed", "security_review", "architecture_review", "business_approval"]
AGENT_SM = {
    ("PROPOSED", "IN_DEVELOPMENT"): _r(["AGENT_OWNER"]),
    ("PROPOSED", "REJECTED"): _r(["BUSINESS_OWNER"], reversible=False),
    ("PROPOSED", "CANCELLED"): _r(["BUSINESS_OWNER", "AGENT_OWNER"], reversible=False),
    ("IN_DEVELOPMENT", "VALIDATING"): _r(["AGENT_OWNER"]),
    ("IN_DEVELOPMENT", "CANCELLED"): _r(["BUSINESS_OWNER", "AGENT_OWNER"], reversible=False),
    ("VALIDATING", "IN_DEVELOPMENT"): _r(["AGENT_OWNER", "INDEPENDENT_VALIDATOR"]),
    ("VALIDATING", "PILOT"): _r(["CHANGE_APPROVER"], ["validation_passed", "security_review"]),
    ("PILOT", "PRODUCTION"): _r(["CHANGE_APPROVER", "BUSINESS_OWNER"], AGENT_GATES),
    ("PILOT", "DEPRECATED"): _r(["BUSINESS_OWNER"]),
    ("PRODUCTION", "DEPRECATED"): _r(["BUSINESS_OWNER"]),
    ("DEPRECATED", "PRODUCTION"): _r(["BUSINESS_OWNER"], AGENT_GATES),
    ("PILOT", "RETIREMENT_IN_PROGRESS"): _r(engine=True),
    ("PRODUCTION", "RETIREMENT_IN_PROGRESS"): _r(engine=True),
    ("DEPRECATED", "RETIREMENT_IN_PROGRESS"): _r(engine=True),
    ("RETIREMENT_IN_PROGRESS", "RETIRED"): _r(engine=True, reversible=False),
    ("RETIREMENT_IN_PROGRESS", "DEPRECATED"): _r(engine=True),   # abort / reopened assessment
    ("RETIRED", "PILOT"): _r(engine=True),                       # restoration (verified artifacts + new grants)
}
DEPLOYMENT_SM = {
    ("PLANNED", "PROVISIONING"): _r(["EXEC_OPERATOR"]),
    ("PROVISIONING", "DEPLOYED"): _r(["EXEC_OPERATOR"]),
    ("PROVISIONING", "FAILED"): _r(["EXEC_OPERATOR"]),
    ("DEPLOYED", "DRAINING"): _r(["EXEC_OPERATOR"]),
    ("DRAINING", "STOPPED"): _r(["EXEC_OPERATOR"]),
    ("DEPLOYED", "STOPPED"): _r(["EXEC_OPERATOR"]),
    ("STOPPED", "DEPLOYED"): _r(["EXEC_OPERATOR"]),
    ("STOPPED", "REMOVAL_PENDING"): _r(["EXEC_OPERATOR"]),
    ("REMOVAL_PENDING", "REMOVED"): _r(["EXEC_OPERATOR"], reversible=False),
    ("REMOVED", "PLANNED"): _r(["EXEC_OPERATOR"]),               # restoration creates a fresh plan
    ("DEPLOYED", "UNKNOWN"): _r(["EXEC_OPERATOR", "AUDITOR"]),
    ("UNKNOWN", "DEPLOYED"): _r(["EXEC_OPERATOR"]),
    ("UNKNOWN", "STOPPED"): _r(["EXEC_OPERATOR"]),
    ("DRAINING", "FAILED"): _r(["EXEC_OPERATOR"]),
}
COMPONENT_SM = {
    ("PLANNED", "ACTIVE"): _r(["COMPONENT_OWNER"]),
    ("ACTIVE", "DEPRECATED"): _r(["COMPONENT_OWNER"]),
    ("DEPRECATED", "ACTIVE"): _r(["COMPONENT_OWNER"]),
    ("ACTIVE", "RETIREMENT_CANDIDATE"): _r(["COMPONENT_OWNER"]),
    ("DEPRECATED", "RETIREMENT_CANDIDATE"): _r(["COMPONENT_OWNER"]),
    ("RETIREMENT_CANDIDATE", "ACTIVE"): _r(["COMPONENT_OWNER"]),
    ("RETIREMENT_CANDIDATE", "DECOMMISSIONING"): _r(engine=True),
    ("DECOMMISSIONING", "DECOMMISSIONED"): _r(engine=True, reversible=False),
    ("DECOMMISSIONING", "FAILED"): _r(engine=True),
    ("FAILED", "DECOMMISSIONING"): _r(engine=True),
    ("DECOMMISSIONING", "RETIREMENT_CANDIDATE"): _r(engine=True),
    ("ACTIVE", "UNKNOWN"): _r(["AUDITOR", "COMPONENT_OWNER"]),
    ("UNKNOWN", "ACTIVE"): _r(["COMPONENT_OWNER"]),
}
RETIREMENT_SM = {
    ("REQUESTED", "ASSESSING"): _r(["EXEC_OPERATOR", "AGENT_OWNER", "BUSINESS_OWNER", "COMPONENT_OWNER"]),
    ("ASSESSING", "BLOCKED"): _r(engine=True),
    ("ASSESSING", "PLAN_READY"): _r(engine=True),
    ("BLOCKED", "ASSESSING"): _r(["EXEC_OPERATOR", "AGENT_OWNER", "BUSINESS_OWNER", "COMPONENT_OWNER"]),
    ("PLAN_READY", "AWAITING_APPROVAL"): _r(engine=True),
    ("AWAITING_APPROVAL", "APPROVED"): _r(engine=True),
    ("AWAITING_APPROVAL", "ASSESSING"): _r(engine=True),         # stale plan -> reassess
    ("APPROVED", "ASSESSING"): _r(engine=True),                  # stale plan -> reassess
    ("APPROVED", "EXECUTING"): _r(engine=True),
    ("EXECUTING", "VERIFYING"): _r(engine=True),
    ("EXECUTING", "RECOVERY_REQUIRED"): _r(engine=True),
    ("EXECUTING", "BLOCKED"): _r(engine=True),                   # brownout surprise
    ("VERIFYING", "RECOVERY_REQUIRED"): _r(engine=True),
    ("VERIFYING", "COMPLETED"): _r(engine=True, reversible=False),
    ("RECOVERY_REQUIRED", "EXECUTING"): _r(["EXEC_OPERATOR"]),
    ("RECOVERY_REQUIRED", "CANCELLED"): _r(["CHANGE_APPROVER"]),
    ("REQUESTED", "CANCELLED"): _r(["BUSINESS_OWNER", "EXEC_OPERATOR"]),
    ("ASSESSING", "CANCELLED"): _r(["BUSINESS_OWNER", "EXEC_OPERATOR"]),
    ("BLOCKED", "CANCELLED"): _r(["BUSINESS_OWNER", "EXEC_OPERATOR"]),
    ("AWAITING_APPROVAL", "CANCELLED"): _r(["BUSINESS_OWNER", "EXEC_OPERATOR"]),
    ("APPROVED", "CANCELLED"): _r(["BUSINESS_OWNER", "CHANGE_APPROVER"]),
}
SMS = {"agent": AGENT_SM, "deployment": DEPLOYMENT_SM, "component": COMPONENT_SM, "retirement": RETIREMENT_SM}

# agent states in which workloads may be admitted (suspension is a separate attribute)
ADMITTING_AGENT_STATES = {"PILOT", "PRODUCTION", "DEPRECATED"}

# ---- default enterprise policy (configurable; versioned) -----------------------------------
DEFAULT_POLICY = {
    "policy_version": "POL-1",
    "approval_ttl_days": 14,
    "brownout_days": 3,
    "legal_hold_blocks_disposal": True,
    "block_in_close_window": True,                 # no retirement execution inside the period-close window
    "close_window": [26, 31],                      # day-of-month, simulated calendar
    "required_roles_by_risk": {
        "LOW": ["BUSINESS_OWNER"],
        "MEDIUM": ["BUSINESS_OWNER", "SECURITY_REVIEWER"],
        "HIGH": ["BUSINESS_OWNER", "SECURITY_REVIEWER", "CHANGE_APPROVER"],
    },
    "component_retirement_roles": ["COMPONENT_OWNER", "SECURITY_REVIEWER"],
    "archive_retention_days": 365,
    "purge_requires_roles": ["DATA_STEWARD", "BUSINESS_OWNER"],
}

EVIDENCE_CLASSES = ["SYNTHETIC_FIXTURE", "EXECUTED_LOCAL_SANDBOX", "LIVE_MODEL_EXECUTION", "LIVE_EXTERNAL_READ",
                    "LIVE_EXTERNAL_MUTATION", "HUMAN_APPROVAL", "DEMO_APPROVAL", "NOT_VERIFIED"]

COMPLETENESS = ["VERIFIED_WITHIN_SCOPE", "PARTIALLY_VERIFIED", "UNKNOWN", "STALE", "CONFLICTING"]
DISPOSITIONS = ["RETAIN", "DETACH_AGENT", "REVOKE_AGENT_GRANT", "DISABLE", "ARCHIVE", "TRANSFER_OWNERSHIP",
                "REVIEW_FOR_RETIREMENT", "DECOMMISSION_AFTER_SEPARATE_APPROVAL", "BLOCKED", "UNKNOWN"]

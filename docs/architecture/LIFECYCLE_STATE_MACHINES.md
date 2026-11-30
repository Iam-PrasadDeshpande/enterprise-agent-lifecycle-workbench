# Lifecycle state machines and authority matrix (generated from `aldw/domain.py`)

Persistent lifecycle states, workflow execution steps (D01-D18) and continuous governance controls are separate. Operational suspension is an orthogonal flag on the agent, not a state.
'governed workflow only' = transition may be performed solely by the persisted retirement engine, never directly by a user or the UI.

## agent

| From | To | Authorized roles | Required gates | Reversible |
|---|---|---|---|---|
| PROPOSED | IN_DEVELOPMENT | AGENT_OWNER | - | yes |
| PROPOSED | REJECTED | BUSINESS_OWNER | - | **no** |
| PROPOSED | CANCELLED | AGENT_OWNER, BUSINESS_OWNER | - | **no** |
| IN_DEVELOPMENT | VALIDATING | AGENT_OWNER | - | yes |
| IN_DEVELOPMENT | CANCELLED | AGENT_OWNER, BUSINESS_OWNER | - | **no** |
| VALIDATING | IN_DEVELOPMENT | AGENT_OWNER, INDEPENDENT_VALIDATOR | - | yes |
| VALIDATING | PILOT | CHANGE_APPROVER | validation_passed, security_review | yes |
| PILOT | PRODUCTION | BUSINESS_OWNER, CHANGE_APPROVER | validation_passed, security_review, architecture_review, business_approval | yes |
| PILOT | DEPRECATED | BUSINESS_OWNER | - | yes |
| PRODUCTION | DEPRECATED | BUSINESS_OWNER | - | yes |
| DEPRECATED | PRODUCTION | BUSINESS_OWNER | validation_passed, security_review, architecture_review, business_approval | yes |
| PILOT | RETIREMENT_IN_PROGRESS | (governed workflow only) | - | yes |
| PRODUCTION | RETIREMENT_IN_PROGRESS | (governed workflow only) | - | yes |
| DEPRECATED | RETIREMENT_IN_PROGRESS | (governed workflow only) | - | yes |
| RETIREMENT_IN_PROGRESS | RETIRED | (governed workflow only) | - | **no** |
| RETIREMENT_IN_PROGRESS | DEPRECATED | (governed workflow only) | - | yes |
| RETIRED | PILOT | (governed workflow only) | - | yes |

## deployment

| From | To | Authorized roles | Required gates | Reversible |
|---|---|---|---|---|
| PLANNED | PROVISIONING | EXEC_OPERATOR | - | yes |
| PROVISIONING | DEPLOYED | EXEC_OPERATOR | - | yes |
| PROVISIONING | FAILED | EXEC_OPERATOR | - | yes |
| DEPLOYED | DRAINING | EXEC_OPERATOR | - | yes |
| DRAINING | STOPPED | EXEC_OPERATOR | - | yes |
| DEPLOYED | STOPPED | EXEC_OPERATOR | - | yes |
| STOPPED | DEPLOYED | EXEC_OPERATOR | - | yes |
| STOPPED | REMOVAL_PENDING | EXEC_OPERATOR | - | yes |
| REMOVAL_PENDING | REMOVED | EXEC_OPERATOR | - | **no** |
| REMOVED | PLANNED | EXEC_OPERATOR | - | yes |
| DEPLOYED | UNKNOWN | AUDITOR, EXEC_OPERATOR | - | yes |
| UNKNOWN | DEPLOYED | EXEC_OPERATOR | - | yes |
| UNKNOWN | STOPPED | EXEC_OPERATOR | - | yes |
| DRAINING | FAILED | EXEC_OPERATOR | - | yes |

## component

| From | To | Authorized roles | Required gates | Reversible |
|---|---|---|---|---|
| PLANNED | ACTIVE | COMPONENT_OWNER | - | yes |
| ACTIVE | DEPRECATED | COMPONENT_OWNER | - | yes |
| DEPRECATED | ACTIVE | COMPONENT_OWNER | - | yes |
| ACTIVE | RETIREMENT_CANDIDATE | COMPONENT_OWNER | - | yes |
| DEPRECATED | RETIREMENT_CANDIDATE | COMPONENT_OWNER | - | yes |
| RETIREMENT_CANDIDATE | ACTIVE | COMPONENT_OWNER | - | yes |
| RETIREMENT_CANDIDATE | DECOMMISSIONING | (governed workflow only) | - | yes |
| DECOMMISSIONING | DECOMMISSIONED | (governed workflow only) | - | **no** |
| DECOMMISSIONING | FAILED | (governed workflow only) | - | yes |
| FAILED | DECOMMISSIONING | (governed workflow only) | - | yes |
| DECOMMISSIONING | RETIREMENT_CANDIDATE | (governed workflow only) | - | yes |
| ACTIVE | UNKNOWN | AUDITOR, COMPONENT_OWNER | - | yes |
| UNKNOWN | ACTIVE | COMPONENT_OWNER | - | yes |

## retirement

| From | To | Authorized roles | Required gates | Reversible |
|---|---|---|---|---|
| REQUESTED | ASSESSING | AGENT_OWNER, BUSINESS_OWNER, COMPONENT_OWNER, EXEC_OPERATOR | - | yes |
| ASSESSING | BLOCKED | (governed workflow only) | - | yes |
| ASSESSING | PLAN_READY | (governed workflow only) | - | yes |
| BLOCKED | ASSESSING | AGENT_OWNER, BUSINESS_OWNER, COMPONENT_OWNER, EXEC_OPERATOR | - | yes |
| PLAN_READY | AWAITING_APPROVAL | (governed workflow only) | - | yes |
| AWAITING_APPROVAL | APPROVED | (governed workflow only) | - | yes |
| AWAITING_APPROVAL | ASSESSING | (governed workflow only) | - | yes |
| APPROVED | ASSESSING | (governed workflow only) | - | yes |
| APPROVED | EXECUTING | (governed workflow only) | - | yes |
| EXECUTING | VERIFYING | (governed workflow only) | - | yes |
| EXECUTING | RECOVERY_REQUIRED | (governed workflow only) | - | yes |
| EXECUTING | BLOCKED | (governed workflow only) | - | yes |
| VERIFYING | RECOVERY_REQUIRED | (governed workflow only) | - | yes |
| VERIFYING | COMPLETED | (governed workflow only) | - | **no** |
| RECOVERY_REQUIRED | EXECUTING | EXEC_OPERATOR | - | yes |
| RECOVERY_REQUIRED | CANCELLED | CHANGE_APPROVER | - | yes |
| REQUESTED | CANCELLED | BUSINESS_OWNER, EXEC_OPERATOR | - | yes |
| ASSESSING | CANCELLED | BUSINESS_OWNER, EXEC_OPERATOR | - | yes |
| BLOCKED | CANCELLED | BUSINESS_OWNER, EXEC_OPERATOR | - | yes |
| AWAITING_APPROVAL | CANCELLED | BUSINESS_OWNER, EXEC_OPERATOR | - | yes |
| APPROVED | CANCELLED | BUSINESS_OWNER, CHANGE_APPROVER | - | yes |

## Default enterprise policy (configurable, versioned)

```
policy_version: POL-1
approval_ttl_days: 14
brownout_days: 3
legal_hold_blocks_disposal: True
block_in_close_window: True
close_window: [26, 31]
required_roles_by_risk: {'LOW': ['BUSINESS_OWNER'], 'MEDIUM': ['BUSINESS_OWNER', 'SECURITY_REVIEWER'], 'HIGH': ['BUSINESS_OWNER', 'SECURITY_REVIEWER', 'CHANGE_APPROVER']}
component_retirement_roles: ['COMPONENT_OWNER', 'SECURITY_REVIEWER']
archive_retention_days: 365
purge_requires_roles: ['DATA_STEWARD', 'BUSINESS_OWNER']
```
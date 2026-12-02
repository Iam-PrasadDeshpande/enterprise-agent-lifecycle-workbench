"""Builds the synthetic multi-platform estate (see estate.py) with identities, grants, consumers and the typed dependency graph."""
from __future__ import annotations
from . import depgraph as dg
from .identity import OWNER_BY_TECH
from .estate import AGENTS, PLATFORMS, build_shared, provision_agent, comp
from . import telemetry
from .store import Store
from .runtime import LocalSandboxAdapter

PERSONAS = {
    "owner.finance": {"roles": ["BUSINESS_OWNER"], "label": "Business owner"},
    "agent.owner": {"roles": ["AGENT_OWNER"], "label": "Agent owner"},
    "component.owner": {"roles": ["COMPONENT_OWNER"], "label": "Component / platform owner"},
    "arch.reviewer": {"roles": ["ARCH_REVIEWER"], "label": "Architecture reviewer"},
    "sec.reviewer": {"roles": ["SECURITY_REVIEWER"], "label": "Security reviewer"},
    "data.steward": {"roles": ["DATA_STEWARD"], "label": "Data steward"},
    "change.approver": {"roles": ["CHANGE_APPROVER"], "label": "Change approver"},
    "exec.operator": {"roles": ["EXEC_OPERATOR"], "label": "Execution operator"},
    "validator.indep": {"roles": ["INDEPENDENT_VALIDATOR"], "label": "Independent validator"},
    "auditor": {"roles": ["AUDITOR"], "label": "Auditor (read only)"},
}
READ = ["get_purchase_orders", "get_goods_receipts", "get_invoice_receipts"]


def seed(path: str, *, mode="INPROC", mcp_url=None, start=True) -> Store:
    s = Store(path)
    ad = LocalSandboxAdapter(s, mode, mcp_url)

    def A(*a, **k):
        return dg.register(s, "seed", *a, verification="VERIFIED", observation="OWNER_ATTESTATION", **k)
    build_shared(s, A)
    invoke = [f"invoke:{a}" for a in AGENTS]
    for iid, res, tools in [("ID-OPS", "OPS", invoke), ("ID-SCHED", "COMP-SCHED", invoke), ("ID-EXT-DASH", "EXT-DASH", READ + ["get_invoice_exceptions"]), ("ID-EXT-CLOSE", "EXT-CLOSE", READ)]:
        g = iid.replace("ID-", "GRANT-")
        s.put("identity", iid, {"id": iid, "agent_id": None, "owner_resource": res, "platform": iid in ("ID-OPS", "ID-SCHED"), "grant": g, "status": "ACTIVE"})
        s.put("grant", g, {"id": g, "tools": tools, "status": "ACTIVE"})
    A("EXT-DASH", "CONSUMES", "COMP-MCP"); A("EXT-DASH", "READS_FROM", "COMP-FINDATA"); A("COMP-SCHED", "WRITES_TO", "COMP-QUEUE")
    for aid, spec in AGENTS.items():
        provision_agent(s, A, aid, spec, versions=("V1", "V2") if aid == "A002" else ("V1",), owner=OWNER_BY_TECH[spec["tech"]])
    A("EXT-CLOSE", "CONSUMES", "A001")                 # period-close consumer of the accrual capability
    A("EXT-CLOSE", "READS_FROM", "COMP-ART-A001")      # ... and of its retained output artifact
    telemetry.seed(s)                                  # synthetic operations & economics telemetry (SYNTHETIC_FIXTURE)
    s.set_meta("last_reconcile", s.now().isoformat())
    s.event(action="WORLD_SEEDED", klass="SYNTHETIC_FIXTURE", extra={"agents": len(AGENTS), "platforms": list(PLATFORMS), "note": "synthetic multi-platform estate; no SAP/cloud connection"})
    if start:
        for d in s.list("deployment"):
            ad.start_deployment(d["id"])
    return s

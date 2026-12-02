"""The synthetic multi-platform agent estate: platforms, 15 agents (SAP-only, Salesforce-only, custom on the
organization's AI Foundation, hybrid SAP+AWS, hybrid SAP+GCP), their dedicated and shared components, and the
footprint analysis used by the cockpit. Everything here is a SYNTHETIC model - no real platform is contacted."""
from __future__ import annotations
from . import depgraph as dg, finance, identity, cleanup
from .store import Store

TECH_LABEL = {"SAP": "SAP-specific", "SALESFORCE": "Salesforce-specific", "CUSTOM_AIF": "Custom on AI Foundation",
              "HYBRID_SAP_AWS": "Hybrid SAP + AWS", "HYBRID_SAP_GCP": "Hybrid SAP + GCP"}

# shared platform estate: host component, shared credential, shared data/service components
PLATFORMS = {
    "PLT-SAP": dict(name="SAP BTP / Joule", vendor="SAP", host="COMP-PLT-SAP", cred="COMP-CRED-SAP", data=["COMP-FINDATA"]),
    "PLT-SFDC": dict(name="Salesforce Agentforce", vendor="Salesforce", host="COMP-PLT-SFDC", cred="COMP-CRED-SFDC", data=["COMP-SFDC-CRM"]),
    "PLT-AIF": dict(name="Organization AI Foundation", vendor="Organization", host="COMP-PLT-AIF", cred="COMP-CRED-AIF", data=["COMP-AIF-MODELGW", "COMP-AIF-KNOWLEDGE"]),
    "PLT-AWS": dict(name="AWS AgentCore / Bedrock", vendor="AWS", host="COMP-PLT-AWS", cred="COMP-CRED-AWS", data=["COMP-AWS-S3DOCS"]),
    "PLT-GCP": dict(name="Google Cloud Vertex / ADK", vendor="Google Cloud", host="COMP-PLT-GCP", cred="COMP-CRED-GCP", data=["COMP-GCP-VERTEX"]),
}
PLATFORM_COMPONENTS = {  # id -> (type, human name)
    "COMP-PLT-SAP": ("Runtime", "SAP BTP Joule runtime (shared)"), "COMP-CRED-SAP": ("Credential or grant", "SAP communication-arrangement credential (shared)"),
    "COMP-FINDATA": ("Data source", "SAP S/4 data service (synthetic)"),
    "COMP-PLT-SFDC": ("Runtime", "Agentforce runtime (shared)"), "COMP-CRED-SFDC": ("Credential or grant", "Salesforce connected-app credential (shared)"),
    "COMP-SFDC-CRM": ("Data source", "Salesforce CRM org (synthetic)"),
    "COMP-PLT-AIF": ("Runtime", "AI Foundation agent runtime (shared)"), "COMP-CRED-AIF": ("Credential or grant", "AI Foundation service credential (shared)"),
    "COMP-AIF-MODELGW": ("Model endpoint", "AI Foundation model gateway (shared)"), "COMP-AIF-KNOWLEDGE": ("Vector store", "Enterprise knowledge index (shared)"),
    "COMP-PLT-AWS": ("Runtime", "AWS AgentCore runtime (shared)"), "COMP-CRED-AWS": ("Credential or grant", "AWS IAM role / access (shared)"),
    "COMP-AWS-S3DOCS": ("Data source", "AWS S3 document store (synthetic)"),
    "COMP-PLT-GCP": ("Runtime", "Vertex agent runtime (shared)"), "COMP-CRED-GCP": ("Credential or grant", "GCP service-account credential (shared)"),
    "COMP-GCP-VERTEX": ("Model endpoint", "Vertex AI platform (shared)"),
}
COMMON_SHARED = [("COMP-MCP", "MCP server"), ("COMP-MODELPROV", "Model endpoint"), ("COMP-OBS", "Observability service"),
                 ("COMP-SCHED", "Scheduler"), ("COMP-QUEUE", "Queue"), ("COMP-GW", "API gateway")]

# id: name, tech, platforms, host platform, workload template, risk, capability, purpose, peer (A2A target), dedicated extras
AGENTS = {
    "A001": dict(name="Accrual Agent", tech="SAP", platforms=["PLT-SAP"], host="PLT-SAP", workload="accrual", risk="HIGH", cap="CAP-ACCRUAL", peer=None, extras=[], purpose="Propose period-end accruals from uninvoiced goods receipts"),
    "A002": dict(name="GR/IR Reconciliation Agent", tech="SAP", platforms=["PLT-SAP"], host="PLT-SAP", workload="grir", risk="MEDIUM", cap="CAP-GRIR", peer=None, extras=[], purpose="Detect GR/IR quantity and value differences"),
    "A003": dict(name="AP Exception Agent", tech="SAP", platforms=["PLT-SAP"], host="PLT-SAP", workload="ap_exceptions", risk="MEDIUM", cap="CAP-APEXC", peer="A002", extras=[], purpose="Classify AP invoice exceptions"),
    "A004": dict(name="Requisition Triage Agent", tech="SAP", platforms=["PLT-SAP"], host="PLT-SAP", workload="sap_requisition_triage", risk="MEDIUM", cap="CAP-REQ", peer=None, extras=[], purpose="Triage purchase requisitions and escalate budget breaches"),
    "A005": dict(name="Sales Order Exception Agent", tech="SAP", platforms=["PLT-SAP"], host="PLT-SAP", workload="sap_sales_exceptions", risk="MEDIUM", cap="CAP-SDEXC", peer=None, extras=[], purpose="Find credit-blocked and blocked sales orders"),
    "A006": dict(name="Lead Qualification Agent", tech="SALESFORCE", platforms=["PLT-SFDC"], host="PLT-SFDC", workload="crm_lead_qualification", risk="LOW", cap="CAP-LEADS", peer=None, extras=[("AGENTFORCE-TOPIC", "Integration")], purpose="Score and route inbound leads"),
    "A007": dict(name="Case Triage Agent", tech="SALESFORCE", platforms=["PLT-SFDC"], host="PLT-SFDC", workload="crm_case_triage", risk="MEDIUM", cap="CAP-CASES", peer=None, extras=[("AGENTFORCE-TOPIC", "Integration")], purpose="Detect support cases at SLA risk"),
    "A008": dict(name="Renewal Risk Agent", tech="SALESFORCE", platforms=["PLT-SFDC"], host="PLT-SFDC", workload="crm_renewal_risk", risk="MEDIUM", cap="CAP-RENEWAL", peer=None, extras=[("AGENTFORCE-TOPIC", "Integration")], purpose="Flag at-risk renewal opportunities"),
    "A009": dict(name="Policy Q&A Agent", tech="CUSTOM_AIF", platforms=["PLT-AIF"], host="PLT-AIF", workload="policy_qa", risk="LOW", cap="CAP-POLICY", peer=None, extras=[("VECTOR-INDEX", "Vector store")], purpose="Answer employee questions from policy documents"),
    "A010": dict(name="Contract Review Agent", tech="CUSTOM_AIF", platforms=["PLT-AIF"], host="PLT-AIF", workload="contract_review", risk="HIGH", cap="CAP-CONTRACT", peer=None, extras=[("VECTOR-INDEX", "Vector store")], purpose="Review contracts for auto-renewal exposure"),
    "A011": dict(name="Master Data Steward Agent", tech="CUSTOM_AIF", platforms=["PLT-AIF"], host="PLT-AIF", workload="master_data_quality", risk="MEDIUM", cap="CAP-MDQ", peer="A009", extras=[("MDM-CACHE", "Memory store")], purpose="Detect duplicate and incomplete master data"),
    "A012": dict(name="Order-to-Cash Reconciler", tech="HYBRID_SAP_AWS", platforms=["PLT-SAP", "PLT-AWS"], host="PLT-AWS", workload="order_to_cash_recon", risk="HIGH", cap="CAP-O2C", peer="A002",
                 extras=[("S3-BUCKET", "Data artifact"), ("SAP-TECHUSER", "Service identity")], purpose="Match SAP sales orders with documents in AWS"),
    "A013": dict(name="Cloud Cost Allocation Agent", tech="HYBRID_SAP_AWS", platforms=["PLT-SAP", "PLT-AWS"], host="PLT-AWS", workload="cloud_cost_allocation", risk="MEDIUM", cap="CAP-COSTALLOC", peer=None,
                 extras=[("S3-COST-EXPORT", "Data artifact"), ("AWS-ROLE", "Credential or grant")], purpose="Allocate AWS cost to SAP cost centers"),
    "A014": dict(name="Demand Forecast Agent", tech="HYBRID_SAP_GCP", platforms=["PLT-SAP", "PLT-GCP"], host="PLT-GCP", workload="demand_forecast", risk="MEDIUM", cap="CAP-FORECAST", peer="A004",
                 extras=[("VERTEX-ENDPOINT", "Model endpoint"), ("GCP-SA", "Service identity")], purpose="Forecast demand from SAP history on Vertex"),
    "A015": dict(name="Invoice Document AI Agent", tech="HYBRID_SAP_GCP", platforms=["PLT-SAP", "PLT-GCP"], host="PLT-GCP", workload="invoice_document_ai", risk="HIGH", cap="CAP-DOCAI", peer="A003",
                 extras=[("DOCAI-PROCESSOR", "Integration"), ("GCP-SA", "Service identity")], purpose="Extract invoice data with Document AI for SAP AP"),
}
TEMPLATE_BY_TECH = {"SAP": ("sap_requisition_triage", ["PLT-SAP"]), "SALESFORCE": ("crm_case_triage", ["PLT-SFDC"]), "CUSTOM_AIF": ("policy_qa", ["PLT-AIF"]),
                    "HYBRID_SAP_AWS": ("cloud_cost_allocation", ["PLT-SAP", "PLT-AWS"]), "HYBRID_SAP_GCP": ("demand_forecast", ["PLT-SAP", "PLT-GCP"])}


def comp(s: Store, id, typ, own, *, owner="platform", agent=None, crit="MEDIUM", env="PROD-SANDBOX", name=None, **kw):
    s.put("component", id, {"id": id, "name": name or id, "resource_identifier": id.lower(), "component_type": typ, "provider": "local-sandbox", "version": "1",
                            "environment": env, "component_owner": owner, "lifecycle_state": "ACTIVE", "ownership_classification": own, "criticality": crit,
                            "retention_policy": "7y-synthetic" if typ in ("Data artifact", "Registry record") else "n/a", "deletion_capability": True,
                            "recovery_capability": typ in ("Data artifact", "Prompt artifact", "Memory store", "Vector store"), "owner_agent": agent,
                            "operational": "ACTIVE", "admission": "OPEN", **kw})


def build_shared(s: Store, A):
    for cid, typ in COMMON_SHARED:
        comp(s, cid, typ, "SHARED", owner="platform-team", crit="HIGH", name=cid)
    for pid, p in PLATFORMS.items():
        s.put("platform", pid, {"id": pid, **p})
        for cid in [p["host"], p["cred"]] + p["data"]:
            if s.get("component", cid):
                continue
            typ, nm = PLATFORM_COMPONENTS[cid]
            extra = {}
            if typ == "Credential or grant":
                g = cid.replace("COMP-CRED-", "GRANT-PLT-")
                s.put("grant", g, {"id": g, "tools": [], "status": "ACTIVE", "kind": "PLATFORM_CREDENTIAL"})
                extra["grant"] = g
            comp(s, cid, typ, "SHARED", owner=f"{p['vendor']}-platform-team", crit="HIGH", name=nm, platform=pid, **extra)
        for d in p["data"]:
            A("COMP-MCP", "READS_FROM", d)
    comp(s, "EXT-DASH", "External application", "EXTERNAL", owner="reporting-team", name="Reporting dashboard (external)")
    comp(s, "EXT-CLOSE", "External application", "EXTERNAL", owner="period-close-team", crit="HIGH", name="Period-close application (external)")


def provision_agent(s: Store, A, aid: str, spec: dict, *, state="PRODUCTION", versions=("V1",), gates=True, owner="Finance Controller"):
    wl_tools = finance.WORKLOADS[spec["workload"]][0]
    tools = list(wl_tools) + ([f"invoke:{spec['peer']}"] if spec.get("peer") else [])
    cap = spec["cap"]
    if not s.get("capability", cap):
        s.put("capability", cap, {"id": cap, "process_name": spec["name"].replace(" Agent", " process"), "business_owner": owner, "process_criticality": "HIGH" if spec["risk"] == "HIGH" else "MEDIUM",
                                  "risk_classification": spec["risk"], "continuity_requirements": "Process must continue manually within 1 business day",
                                  "replacement_capability": f"MANUAL-SOP-{aid}", "lifecycle_status": "ACTIVE"})
        s.put("process", f"PROC-{aid}", {"id": f"PROC-{aid}", "capability": cap, "name": spec["name"].replace(" Agent", " process"), "accountable": owner})
    gid, iid = f"GRANT-{aid}", f"ID-{aid}"
    s.put("grant", gid, {"id": gid, "tools": tools, "status": "ACTIVE"})
    s.put("identity", iid, {"id": iid, "agent_id": aid, "grant": gid, "status": "ACTIVE"})
    s.put("agent", aid, {"id": aid, "capability": cap, "agent_name": spec["name"], "purpose": spec["purpose"], "business_owner": owner, "technical_owner": "Platform Engineering",
                         "risk_classification": spec["risk"], "lifecycle_state": state, "suspended": False, "admission": "OPEN", "agent_type": "WORKLOAD_MODEL_CAPABLE",
                         "retirement_policy": "RETIRE-STD-1", "supported_environments": ["PROD-SANDBOX"], "identity": iid, "history": [],
                         "technology": spec["tech"], "platforms": spec["platforms"], "host_platform": spec["host"], "workload": spec["workload"], "peer": spec.get("peer"),
                         "gates": {g: bool(gates) for g in ("validation_passed", "security_review", "architecture_review", "business_approval")}})
    own = f"{aid}-owner"
    comp(s, f"COMP-ID-{aid}", "Service identity", "DEDICATED", agent=aid, owner=own, grant=gid, name=f"{aid} MCP service identity")
    comp(s, f"COMP-GRANT-{aid}", "Credential or grant", "DEDICATED", agent=aid, owner=own, grant=gid, name=f"{aid} MCP tool grant")
    comp(s, f"COMP-PROMPT-{aid}", "Prompt artifact", "DEDICATED", agent=aid, owner=own, name=f"{aid} prompt/config")
    comp(s, f"COMP-MEM-{aid}", "Memory store", "DEDICATED", agent=aid, owner=own, name=f"{aid} working memory")
    comp(s, f"COMP-ART-{aid}", "Data artifact", "DEDICATED", agent=aid, owner=own, crit="HIGH", name=f"{aid} retained outputs")
    comp(s, f"COMP-REG-{aid}", "Registry record", "DEDICATED", agent=aid, owner="governance", name=f"{aid} registry record")
    s.put("registry", f"REG-{aid}", {"id": f"REG-{aid}", "agent_id": aid, "status": "ACTIVE" if state in ("PILOT", "PRODUCTION") else "DRAFT", "discoverable": state in ("PILOT", "PRODUCTION")})
    s.put("schedule", f"SCH-{aid}", {"id": f"SCH-{aid}", "agent_id": aid, "cron": "daily 06:00 (simulated)", "enabled": True})
    for suffix, typ in spec["extras"]:
        cid = f"COMP-{suffix}-{aid}"; extra = {}
        if typ in ("Service identity", "Credential or grant"):
            g = f"GRANT-{suffix}-{aid}"
            s.put("grant", g, {"id": g, "tools": [], "status": "ACTIVE", "kind": "AGENT_DEDICATED_PLATFORM_PRINCIPAL"}); extra["grant"] = g
        comp(s, cid, typ, "DEDICATED", agent=aid, owner=own, name=f"{aid} {suffix.lower().replace('-', ' ')}", **extra)
        A(aid, "DEPENDS_ON" if typ != "Data artifact" else "WRITES_TO", cid)
    A(aid, "AUTHENTICATES_AS", f"COMP-ID-{aid}"); A(f"COMP-ID-{aid}", "AUTHORIZED_BY", f"COMP-GRANT-{aid}")
    A(aid, "DEPENDS_ON", f"COMP-PROMPT-{aid}"); A(aid, "STORES_STATE_IN", f"COMP-MEM-{aid}"); A(aid, "WRITES_TO", f"COMP-ART-{aid}")
    A(aid, "REGISTERED_IN", f"COMP-REG-{aid}"); A(aid, "ROUTED_THROUGH", "COMP-GW"); A(aid, "CONSUMES", "COMP-MCP"); A(aid, "CONSUMES", "COMP-MODELPROV")
    for p in spec["platforms"]:                                   # platform dependencies: shared credential + shared data/service components
        P = PLATFORMS[p]
        A(aid, "CONSUMES", P["cred"])
        for d in P["data"]:
            A(aid, "READS_FROM", d)
    A(aid, "DEPENDS_ON", PLATFORMS[spec["host"]]["host"])
    if spec.get("peer"):
        A(aid, "INVOKES", spec["peer"])
    identity.provision(s, aid, spec, owner)
    cleanup.provision(s, aid, spec)
    for v in versions:
        vid, did = f"AV-{aid}-{v}", f"DEP-{aid}-{v}"
        s.put("agent_version", vid, {"id": vid, "agent_id": aid, "version": v, "prompt_version": f"prompt-{aid}-{v}", "model_binding": "fixture-model/1 (live inference DEFERRED_NOT_AUTHORIZED)",
                                     "tool_bindings": tools, "state": "ACTIVE" if state in ("PILOT", "PRODUCTION") else "DRAFT"})
        provision_deployment(s, A, aid, did, vid, v, state)
    return gid


def provision_deployment(s: Store, A, aid, did, vid, v, agent_state="PRODUCTION"):
    spec = s.data("agent", aid)
    s.put("deployment", did, {"id": did, "agent_id": aid, "version_id": vid, "env": "PROD-SANDBOX", "environment": "PROD-SANDBOX", "runtime_resource_id": f"COMP-RT-{did}",
                              "host_platform": spec["host_platform"], "configuration_digest": "sha256:" + f"{aid}{v}".encode().hex()[:16], "desired_state": "RUNNING",
                              "observed_state": "STOPPED", "state": "DEPLOYED", "admission": "OPEN", "observed_at": None, "history": []})
    comp(s, f"COMP-RT-{did}", "Runtime", "DEDICATED", agent=aid, owner=f"{aid}-owner", name=f"{aid} {v} runtime instance")
    A(did, "HOSTED_ON", f"COMP-RT-{did}", version_scope=v)
    A(f"COMP-RT-{did}", "HOSTED_ON", PLATFORMS[spec["host_platform"]]["host"], version_scope=v)
    A(did, "SCHEDULED_BY", "COMP-SCHED", version_scope=v); A(did, "READS_FROM", "COMP-QUEUE", version_scope=v); A(did, "WRITES_TO", "COMP-OBS", version_scope=v)


def tech_of(store, aid): return store.data("agent", aid)["technology"]


def footprint(s: Store, aid: str) -> dict:
    """What an agent owns (dedicated), what it shares (platform/shared components, with other consumers), and who depends on it."""
    ag = s.data("agent", aid)
    mine = {c["id"]: c for c in s.list("component", owner_agent=aid)}
    deps = {d["id"] for d in s.list("deployment", agent_id=aid)}
    scope = {aid} | set(mine) | deps
    shared, seen = [], set()
    for d in dg.edges(s):
        if d["source_resource_id"] in scope and d["target_resource_id"] not in scope:
            t = d["target_resource_id"]
            c = s.get("component", t)
            if c and t not in seen and c["data"]["ownership_classification"] in ("SHARED", "EXTERNAL"):
                seen.add(t)
                others = sorted({dg.owner_agent(s, x) or x for x in dg.direct_consumers(s, t)} - {aid, None})
                plat = c["data"].get("platform") or next((p for p, P in PLATFORMS.items() if t in (P["host"], P["cred"]) or t in P["data"]), None)
                shared.append({"id": t, "name": c["data"].get("name", t), "type": c["data"]["component_type"], "platform": plat, "other_consumers": others,
                               "consumers_after_retirement": len(others), "effect": "RETAINED (still serves others)" if others else "LAST KNOWN CONSUMER -> review for component retirement"})
    inbound = [{"source": d["source_resource_id"], "relationship": d["relationship_type"], "target": d["target_resource_id"]} for d in dg.edges(s)
               if d["target_resource_id"] in ({aid} | deps | {c for c in mine if s.data("component", c)["component_type"] in ("Data artifact",)}) and d["source_resource_id"] not in scope
               and d["relationship_type"] in ("CONSUMES", "INVOKES", "READS_FROM")]
    return {"agent": aid, "name": ag["agent_name"], "technology": ag["technology"], "technology_label": TECH_LABEL.get(ag["technology"], ag["technology"]), "platforms": ag["platforms"],
            "host_platform": ag["host_platform"], "state": ag["lifecycle_state"], "dedicated": sorted(({"id": i, "type": c["component_type"], "operational": c.get("operational"), "name": c.get("name", i)} for i, c in mine.items()), key=lambda x: x["id"]),
            "shared": sorted(shared, key=lambda x: (x["platform"] or "~", x["id"])), "peers_out": [d["target_resource_id"] for d in dg.edges(s) if d["source_resource_id"] == aid and d["relationship_type"] == "INVOKES"],
            "inbound_consumers": inbound, "deployments": sorted(deps)}

"""Data-driven content: the retirement journey, scenario presets, prompt chips and branding strings.
Stage pages render from this data through one template, so every stage has the same structure."""

BRAND = {"name": "ALDW", "product": "Agent Lifecycle Cockpit", "version": "v0.3.0", "build": "multi-platform estate",
         "disclaimer": "Demo and learning purposes only. Synthetic data; no live SAP, Salesforce, AWS, GCP or AI Foundation system is connected. "
                       "No live model inference. Approvals are DEMO_APPROVAL. Independent prototype, not affiliated with any vendor.",
         "footer_owner": "© 2026 Prasad Deshpande · Independent work"}

# technology scenario presets (like the reference's scenario selector): label, focus agent, one-line story
PRESETS = {
    "A": ("SAP-specific agent", "A004", "One platform (SAP). Another platform's agent (GCP hybrid A014) calls it, so retirement needs consumer acknowledgement."),
    "B": ("Salesforce-specific agent", "A006", "Dedicated Agentforce topic goes; the shared Salesforce credential stays for the sibling agents."),
    "C": ("Custom agent on AI Foundation", "A009", "Dedicated vector index archived; shared knowledge index and model gateway retained; A011 is a peer consumer."),
    "D": ("Hybrid SAP + AWS", "A012", "Shares SAP and AWS credentials. Dedicated SAP tech-user and S3 bucket are retired; both shared credentials stay."),
    "E": ("Hybrid SAP + GCP", "A014", "Shares SAP and GCP credentials. Dedicated GCP service account and Vertex endpoint are retired."),
    "F": ("Last consumer of a platform credential", "A008", "A008 is the last Salesforce agent after A006/A007: the credential becomes a retirement CANDIDATE, never auto-deleted."),
    "G": ("Finance close dependency", "A001", "SAP finance agent with an external period-close consumer and pending accrual obligation."),
    "H": ("Cross-platform identity lifecycle", "A012", "Owner leaves (reassign + recertify, no retirement); retiring A012 revokes SAP/Entra/delegated/MCP access (simulated), keeps shared identities, and orphaned access blocks closure. See Operate → Identity & permissions."),
}

JOURNEY = [
    dict(n=1, key="understand", icon=":material/travel_explore:", title="Understand the footprint", short="Understand footprint",
         question="What does this agent own, what does it share across platforms, and who depends on it?",
         lead="Agent owner", support="Platform / component owner",
         how=["Resolve the agent's dedicated components (runtime, identity, prompt, memory, artifacts, platform-specific extras).",
              "Resolve the shared components it consumes: platform credentials, hosts, MCP gateway, model gateway, data services.",
              "Find inbound dependants: peer agents (A2A across platforms) and external applications.",
              "Run the read-only impact preview: dispositions, blockers, completeness and required approvals."],
         gets="Footprint map and an impact preview. Nothing is changed in this stage."),
    dict(n=2, key="plan", icon=":material/fact_check:", title="Plan and approve", short="Plan & approve",
         question="What exactly will happen to each component, and who has to approve it?",
         lead="Execution operator", support="Business owner · Security reviewer · Change approver",
         how=["Create the retirement request and generate a versioned plan bound to a dependency snapshot.",
              "Clear blockers: acknowledge dependants, resolve unknown dependencies, respect legal holds.",
              "Dry-run the plan: prerequisites and side effects are evaluated with zero mutations.",
              "Collect the approvals the risk policy requires; each binds to the plan hash and expires."],
         gets="An APPROVED plan: dispositions per component, bound approvals, residual risks."),
    dict(n=3, key="execute", icon=":material/play_circle:", title="Execute the retirement", short="Execute",
         question="Can we retire safely: reversible controls first, irreversible actions last?",
         lead="Execution operator", support="Business owner (obligations) · Platform team",
         how=["Close admission and start the brownout on the simulated business calendar (reversible).",
              "Watch for unexpected consumers; one reopens the assessment and restores access.",
              "Resolve open finance obligations; revoke the agent's own grants; stop and remove dedicated runtimes.",
              "Archive artifacts, end the agent's dependency edges and reconcile the registry."],
         gets="A persisted step log (D01-D14) with intent vs observed result for every step."),
    dict(n=4, key="verify", icon=":material/verified:", title="Verify and reconcile", short="Verify & reconcile",
         question="Is the agent really gone, and is everything else still working?",
         lead="Independent validator", support="Security reviewer · Platform owner",
         how=["Probe every exposed path: gateway, direct worker endpoint, port, scheduler queue, cached token at tool layer and MCP.",
              "Re-run every surviving agent and external consumer and compare with the baseline.",
              "Confirm shared platform credentials and components are still ACTIVE.",
              "Detect drift between registry, desired and observed runtime state."],
         gets="Operational verification table and a surviving-consumer regression result."),
    dict(n=5, key="close", icon=":material/task_alt:", title="Close and follow up", short="Close & follow up",
         question="Is closure accepted on evidence, and what is left to decide?",
         lead="Independent validator", support="Business owner · Component owner · Data steward",
         how=["Evaluate closure criteria C1-C9; each needs evidence, and the validator must not be the executor.",
              "Record residual risks; completed accounting effects stay untouched.",
              "Open separate component retirements for shared components that lost their last consumer.",
              "Restore (verified artifacts, new grants) or export tamper-evident evidence."],
         gets="Closure evidence, retirement candidates, evidence export and optional restoration."),
]

PROMPT_CHIPS = [
    "Retire A012 and show what shared SAP and AWS stays",
    "What happens if I retire the Lead Qualification Agent?",
    "Who depends on the shared SAP credential, can we decommission it?",
    "Which agents are hybrid?",
    "Which agents use Salesforce?",
    "Which agents are the last consumer of a shared component?",
    "What happens if I retire A009?",
    "Which agents are retirement candidates and why?",
    "Which agents breach budget?",
    "Which agents depend on a model preset reaching end-of-life?",
    "Show me the hands-on simulations",
]

LANES = ["Experience", "Control plane", "Retirement engine", "Gateway & admission", "Agent runtime", "MCP tool layer", "Platforms", "Credentials & data", "Evidence"]

STATES = ["PROPOSED", "IN_DEVELOPMENT", "VALIDATING", "PILOT", "PRODUCTION", "DEPRECATED", "RETIREMENT_IN_PROGRESS", "RETIRED"]

ROLE_PERSONA = {"BUSINESS_OWNER": "owner.finance", "AGENT_OWNER": "agent.owner", "COMPONENT_OWNER": "component.owner", "ARCH_REVIEWER": "arch.reviewer",
                "SECURITY_REVIEWER": "sec.reviewer", "DATA_STEWARD": "data.steward", "CHANGE_APPROVER": "change.approver", "EXEC_OPERATOR": "exec.operator",
                "INDEPENDENT_VALIDATOR": "validator.indep", "AUDITOR": "auditor"}

PLATFORM_COLOR = {"PLT-SAP": "#0a6ed1", "PLT-SFDC": "#00a1e0", "PLT-AIF": "#6a1b9a", "PLT-AWS": "#e8710a", "PLT-GCP": "#188038"}

"""Storyboard for the ALDW demo video: narration (agent voice) + on-screen key details per scene. Pure data; scripts/make_demo_video.py drives the app.
Message: retiring an AI agent is NOT only a technical switch-off. It is a business decision with owners, customers, money, access, evidence and lessons attached.
Everything shown is synthetic / simulated; the script never claims live SAP, Entra, AWS or vendor connections."""

SCENES = [
    dict(id="intro", step="INTRO", title="Retiring an AI agent is not a technical task",
         bullets=["It is a business decision with technical consequences", "Owners · customers · money · access · evidence · lessons", "Live demo of the Agent Lifecycle Workbench, synthetic data only"],
         say=("Hello. I am the voice of the Agent Lifecycle Workbench. In this demo you will see how an enterprise can retire an AI agent safely. "
              "The key message: retiring an agent is not a technical switch off. It is a business decision with technical consequences. "
              "Someone is accountable. Someone depends on it. Money may be owed. Access has to disappear everywhere. And an auditor must be able to see proof. "
              "Everything you will see runs on synthetic data and a simulated calendar. No real S A P, Salesforce, Microsoft or cloud system is contacted.")),
    dict(id="home", step="1 · THE COCKPIT", title="One cockpit, fifteen governed agents",
         bullets=["15 synthetic agents · 5 technology profiles · 144 components · 301 dependencies", "The advisor is read-only: it explains, it never retires anything", "Humans decide through governed steps"],
         say=("This is the cockpit. Every agent has a lifecycle state, an accountable business owner, and a technology profile: S A P, Salesforce, a custom platform, or hybrids with Amazon or Google cloud. "
              "The advisor answers questions in plain language, but it is strictly read only. It plans typed look ups, shows you its trace, and politely refuses to retire anything. "
              "Decisions belong to people, through governed steps.")),
    dict(id="arch", step="2 · ARCHITECTURE", title="Clear boundaries: what is trusted, what is modelled",
         bullets=["Control plane = trusted authority (roles, state machines, evidence)", "Runtime sandbox = executed locally", "Platforms = modelled, dashed, NOT live (0 live interfaces)", "Shared components stay · dedicated components go"],
         say=("The architecture is drawn with clear boundaries. The control plane is the only place with authority: it enforces roles and state machines. The runtime is a local sandbox. "
              "The agent platforms are modelled, shown with a dashed border, and never contacted. A legend explains every line style. "
              "On a phone the same diagrams switch to a vertical layout. The most important idea on this page: some components are shared by many agents, and those must survive any single retirement.")),
    dict(id="build", step="3 · RUN THE LIFECYCLE", title="Gates and signals before anyone talks about retirement",
         bullets=["Four human gates: validation · security · architecture · business", "Promotion also needs PROMOTION_READY (signals never act alone)", "Usage · cost · quality · safety · business value, all synthetic"],
         say=("Retirement starts long before the switch off. Every agent passes four human gates: validation, security, architecture and business approval. "
              "Moving from pilot to production now also needs a promotion signal, built from evaluation scores, error rates, cost per successful outcome and open security findings. "
              "Signals are recommendations with evidence. They never change a state by themselves. A person still decides.")),
    dict(id="econ", step="4 · MONEY AND VALUE", title="Cost belongs to a business owner",
         bullets=["Portfolio: usage, cost, cost per outcome, eval score, signals", "Chargeback by business owner", "Deprecation candidates: low usage · cost over budget · quality drift · value below target"],
         say=("Cost and value belong to a business owner, not to the platform team. The portfolio view shows usage, cost, cost per outcome, quality and signals for every agent, and charges the cost back to the owning business unit. "
              "This is where a retirement conversation begins: an agent with falling usage, a budget overrun, drifting quality or missing business value becomes a deprecation candidate. A recommendation, never an order.")),
    dict(id="owner", step="5 · PEOPLE CHANGE JOBS", title="The owner leaves: reassign and recertify, do not retire",
         bullets=["Owner leaves → ownership OWNER_UNAVAILABLE, recertification opens", "Agent keeps running: no automatic retirement", "Delegated access of the leaver must be re-issued or revoked", "Tenant scan finds undeclared access (simulated)"],
         say=("People change jobs. When the accountable owner leaves, the agent is not retired, and it is not left orphaned either. Ownership becomes unavailable, access recertification opens, and delegated access granted on the leaver's behalf is flagged. "
              "A new owner is assigned, the security reviewer recertifies every permission, and the agent keeps running. "
              "Now watch the last step: a simulated tenant scan finds access that nobody declared. This is how permissions get orphaned in real life.")),
    dict(id="j1", step="6 · UNDERSTAND THE FOOTPRINT", title="Who depends on this agent?",
         bullets=["DEDICATED: retired with the agent", "SHARED: detached, never deleted", "Dependants outside the agent are listed before any decision"],
         say=("The retirement journey starts with understanding the footprint. What belongs only to this agent, and goes with it? What is shared with other agents, and must stay? "
              "And who depends on it? Before anyone says yes, the people and systems that rely on this agent must be known. Shared S A P and cloud credentials are detached, never deleted, because other agents still need them.")),
    dict(id="j2", step="7 · PLAN, NOTIFY, APPROVE", title="Notice to consumers, then approvals by role",
         bullets=["Consumer usage report + delegation chains (agent-to-agent)", "Consumer notice: 14 days (simulated), waiver only by security with a reason", "Approvals bound to the plan hash · business owner · security reviewer · change approver"],
         say=("Next, the plan. First, the people who use the agent are told: a usage report lists consumers and delegation chains, and a notice window gives them time to prepare. "
              "Only the security reviewer can waive that notice, and only with a written reason. A dry run proves the plan changes nothing yet. "
              "Then approvals: each approval comes from a different role, and is bound to the exact plan. If a dependency changes afterwards, the approval becomes stale.")),
    dict(id="j3", step="8 · EXECUTE", title="The notice period is enforced",
         bullets=["Execution refused while the notice period is active", "Admission closed first (brownout), then finance obligations, access, runtime, artifacts, registry", "Every step persisted and evidenced"],
         say=("Now execution. Watch what happens when the operator tries to run immediately: the system refuses, because the consumer notice period is still active. Business rules are enforced, not suggested. "
              "We advance the simulated calendar by fourteen days, and run again. New requests are closed first, in a brownout. Then finance obligations are resolved, access is revoked, the runtime is stopped, artifacts are archived and registries are updated. "
              "Every step is persisted and recorded in a tamper evident evidence chain.")),
    dict(id="j4", step="9 · VERIFY", title="Success is proof, not a green command",
         bullets=["Every exposed path is attempted and must be DENIED", "SAP · Entra · MCP access attempts rejected (simulated)", "Cleanup items verified: memory, S3, credentials, gateway, registries, Portkey, eval suite", "Surviving agents identical to baseline"],
         say=("A command finishing is not success. Verification attempts every exposed path to the retired agent, and each one must be denied. S A P, Microsoft Entra and tool access attempts are rejected. "
              "Each cleanup item, such as memory, storage, credentials, gateway targets and registries, is verified and evidenced. And the surviving agents are compared with their baseline, to prove nobody else was harmed.")),
    dict(id="block", step="10 · CLOSURE CAN BE REFUSED", title="Orphaned access blocks closure until people sign off",
         bullets=["Residual access found → closure criterion C10 fails", "Only the security reviewer resolves it, by revoking (no accept-the-risk)", "Joint IT + business sign-off, then an independent validator closes"],
         say=("Here is the part that makes retirement a business control. The undeclared access found earlier is still active, so the independent validator's closure is refused. There is no accept the risk button. The security reviewer must revoke it. "
              "Then both sides sign off: the business owner confirms the business is covered, and I T confirms access is gone. Only then can an independent validator, who is never the executor, close the retirement.")),
    dict(id="close", step="11 · CLOSE AND LEARN", title="Closure, report, lessons and a successor manifest",
         bullets=["Closure criteria C1–C15 with evidence", "Retirement report: why · owner · successor · what was removed", "Lessons learned + machine-readable successor manifest", "Tamper-evident evidence export"],
         say=("Closure is accepted, with fifteen criteria met and evidence for each. The retirement report records why the agent was retired, who was accountable, what the successor is, and what was removed. "
              "The business owner adds lessons learned, so the next retirement is better. A machine readable manifest tells successors what changed. And the whole story can be exported as tamper evident evidence.")),
    dict(id="sims", step="12 · TRY IT YOURSELF", title="Hands-on simulations with before and after views",
         bullets=["22 scenarios: failures, stale approvals, legal hold, brownout, restoration", "Identity scenario: before / after permission views", "Simulated revocation is labelled, never presented as live"],
         say=("You can try this yourself. The simulations library covers failures and edge cases: stale approvals, legal holds, unexpected consumers, partial failures and restoration. "
              "The identity scenario shows before and after permission views, clearly labelled as simulated revocation in a synthetic S A P and Microsoft Entra ledger.")),
    dict(id="evid", step="13 · ASSURANCE", title="Evidence an auditor can verify",
         bullets=["Hash-chained evidence: tamper-evident, not non-repudiation", "Acceptance criteria and findings with explicit SOURCE_MISSING states", "No claim beyond the evidence"],
         say=("For assurance, every action is a hash chained evidence event, and the chain is verified live. We are honest about limits: it is tamper evident, not proof of who acted. "
              "Acceptance criteria show what passed. And findings whose source document is missing are shown as source missing, rather than invented.")),
    dict(id="ref", step="14 · INDUSTRY ALIGNMENT", title="Aligned with industry and research guidance",
         bullets=["AWS · Okta · OWASP · Google · NIST · OpenAI · Anthropic · arXiv", "Core lifecycle: build → run → review → deprecate and notify → decommission → close and preserve → respond", "Search-excerpt evidence only; no compliance claimed"],
         say=("Finally, the design is compared with industry and research guidance, from cloud providers, identity vendors, standards bodies and frontier A I labs. The core lifecycle is the same everywhere: run, review, deprecate and notify, decommission, close and preserve, and respond to incidents. "
              "The sources tab states what each source says and what is, and is not, built. No compliance is claimed.")),
    dict(id="outro", step="CLOSING", title="Retirement is a business process with technical proof",
         bullets=["Accountable owners, informed consumers, resolved obligations", "Access gone everywhere, shared services protected", "Independent validation, joint sign-off, lessons learned", "enterprise-agent-lifecycle-workbench.streamlit.app"],
         say=("To close. Agent retirement is a business process with technical proof. Accountable owners decide. Consumers are told. Obligations are resolved. Access disappears everywhere, while shared services are protected. "
              "An independent validator closes it, and the organization learns from it. Thank you for watching. The workbench is live, synthetic, and open for you to explore.")),
]

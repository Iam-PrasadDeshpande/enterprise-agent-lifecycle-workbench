"""Industry and research practices relevant to agent retirement, mapped to ALDW. Evidence status is honest: every source below was seen as a search
excerpt only (SEARCH_EXCERPT_ONLY) unless the source register already holds a full page read. Nothing here claims compliance with any of them."""
from __future__ import annotations

HONESTY = ("Compiled from web-search excerpts on 2026-12-02, not from full-document reads (except where the source register shows VERIFIED_PAGE_READ). "
           "Vendor and secondary write-ups are labelled. No Stanford publication on agent decommissioning was found; the one Stanford HAI item is listed as 'searched, nothing on retirement'. "
           "ALDW is a project reference model; no standard or vendor framework is claimed as implemented.")

# id, source, publisher, kind, url, what it says about retirement, ALDW status, ALDW mechanism, caveat
PRACTICES = [
    ("P01", "Agentic AI Lens: decommissioning (AGENTSUS03-BP04) and AGENTOPS03", "AWS", "VENDOR_GUIDANCE", "https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentsus03-bp04.html",
     "Define a decommissioning lifecycle (active, under review, deprecated, decommissioned); flag agents past an inactivity threshold for owner review; unretired agents keep live permissions.",
     "COVERED", "Lifecycle state machine; DEPRECATION_CANDIDATE signal (usage / cost / quality / value); retirement D01-D18", "AGENTOPS03 pages are VERIFIED_PAGE_READ in the source register (R01, R02); BP04 text is an excerpt."),
    ("P02", "AI agent lifecycle management: identity-first security", "Okta", "VENDOR_GUIDANCE", "https://www.okta.com/identity-101/ai-agent-lifecycle-management/",
     "Impact assessment, immediate credential revocation, archive per retention, knowledge-transfer documentation, remove dependencies so no residual access remains.",
     "ADDED", "Identity ledger revoke + orphan scan (C10); retirement report with lessons and handover (new); archive digest (C6)", "Single-vendor view."),
    ("P03", "OWASP Top 10 for Agentic Applications 2026", "OWASP GenAI Security Project", "COMMUNITY_STANDARD", "https://genai.owasp.org/2025/12/09/owasp-genai-security-project-releases-top-10-risks-and-mitigations-for-agentic-ai-security/",
     "Identity is central; agents are non-human identities with an accountable human owner; dormant or orphaned agents are deprovisioned.",
     "COVERED", "Owner-leaves recertification, accountable-owner register, residual-access scan; ALDW never auto-retires (human gates)", "Exact lifecycle wording not verified from the OWASP document itself."),
    ("P04", "OWASP agentic top 10 summary (ownership and lifecycle governance)", "Teleport", "SECONDARY", "https://goteleport.com/blog/owasp-top-10-agentic-applications",
     "Summarises OWASP: each agent tied to a responsible owner; automated deprovisioning of dormant or orphaned agents.", "COVERED", "As P03", "Secondary, vendor blog."),
    ("P05", "Google's approach for secure AI agents (SAIF 2.0 agent guidance)", "Google", "VENDOR_GUIDANCE", "https://services.google.com/fh/files/misc/google_approach_for_secure_ai_agents.pdf",
     "Separate agent identities, granular IAM and least privilege; propagate the user's identity to tools; users can inspect, approve and revoke agent permissions.",
     "PARTIAL", "Per-agent entitlement ledger and permission views; user-identity propagation to tools is not modelled", "Only excerpts seen; identity-lifecycle (rotation, decommission) stages unverified."),
    ("P06", "Accelerating the adoption of software and AI agent identity and authorization (concept paper)", "NIST NCCoE", "STANDARDS_BODY_DRAFT", "https://www.nccoe.nist.gov/publications/other/accelerating-adoption-software-and-ai-agent-identity-and-authorization-concept",
     "Identification, authorization, auditing and non-repudiation of agents; planned SP 1800-series practice guide.",
     "PARTIAL", "Hash-chained audit evidence (tamper-evident only); signed non-repudiable evidence is NOT built", "Concept paper (Feb 2026), not a final standard."),
    ("P07", "Practices for governing agentic AI systems", "OpenAI", "INDUSTRY_PAPER", "https://openai.com/index/practices-for-governing-agentic-ai-systems/",
     "Agentic systems need agreed baseline practices; a human party is accountable; the paper has a section on interruptibility and maintaining control.",
     "COVERED", "Accountable owner; emergency suspend kept separate from retirement; server-side role gates", "Contents of the interruptibility section were not read."),
    ("P08", "Infrastructure for AI Agents", "Chan et al. (arXiv 2501.10114, TMLR 2025)", "ACADEMIC_PAPER", "https://arxiv.org/abs/2501.10114",
     "Agent infrastructure for attribution, interaction shaping and response: oversight layers, rollback, incident reporting.",
     "ADDED", "Attribution via accountable owner + evidence; restore agent (rollback); incident records with post-incident review (new)", "Authors are not Stanford-affiliated per the excerpts; do not cite as a Stanford paper."),
    ("P09", "Commitments on model deprecation and preservation", "Anthropic", "VENDOR_POLICY", "https://www.anthropic.com/research/deprecation-commitments",
     "Preserve weights of released models; record a post-deployment report and interview before retirement; Opus 3 was the first full run.",
     "ADDED", "Archive digest + retained artifacts; retirement report preserved with the evidence chain", "Applies to model retirement, used here by analogy for agents; model-preference follow-up is outside ALDW."),
    ("P10", "Model deprecations (lifecycle Active, Legacy, Deprecated, Retired)", "Anthropic", "VENDOR_DOCS", "https://platform.claude.com/docs/about-claude/model-deprecations",
     "Staged lifecycle, retirement date assigned at Deprecated, notice by email and docs, customers can find affected usage by key and model.",
     "ADDED", "Consumer usage report + opt-in notice window before execution (new); DEPRECATED stage; MODEL_EOL tasks", "Notice period differs across doc versions (6 months vs 60 days); check the live page."),
    ("P11", "Unified Agent Lifecycle Management", "arXiv 2601.15630", "ACADEMIC_PAPER", "https://arxiv.org/pdf/2601.15630",
     "Little existing guidance on governing and managing fleets of agents across their lifecycle; proposes a lifecycle management blueprint.", "COVERED", "Estate-level lifecycle, registry, dependency graph", "Excerpt only."),
    ("P12", "Agent sprawl governance maturity model", "arXiv 2604.16338", "ACADEMIC_PAPER", "https://arxiv.org/abs/2604.16338",
     "Names sprawl patterns: duplicate functions, shadow agents, orphaned agents, permission creep, unmonitored delegation chains.",
     "ADDED", "Orphan scan (C10); delegation-chain audit with inherited reach and C14 (new)", "Version date unclear in the listing."),
    ("P13", "Agent governance briefs (loyalty, multi-agent risk)", "Stanford HAI", "ACADEMIC_POLICY", "https://hai.stanford.edu/policy/designing-loyalty-ai-agents-and-conflicts-of-interest",
     "Searched for decommissioning guidance: none found. Notes multi-agent coordination risk and fiduciary duty for developers and deployers.",
     "NOT_APPLICABLE", "Motivates the delegation-chain audit only indirectly", "Nothing on retirement; included to show the search was made."),
    ("P14", "What is AI agent sprawl", "IBM", "VENDOR_GUIDANCE", "https://www.ibm.com/think/topics/ai-agent-sprawl",
     "Centralised inventory of each agent's owner, purpose and data access to counter sprawl.", "COVERED", "Agent registry with owner, purpose, footprint", "Vendor explainer."),
]

LIFECYCLE = [
    # stage, industry term, ALDW state / control, signals and gates, evidence
    ("1 Propose and build", "Development / pilot", "PROPOSED → IN_DEVELOPMENT → VALIDATING → PILOT", "Role-bound transitions; validation + security gates", "Gate events"),
    ("2 Run", "Active / production", "PRODUCTION", "Four human gates + PROMOTION_READY; telemetry signals (budget, safety, SDK, model end-of-life); accountable owner; per-agent identity ledger", "Signal evaluations, threshold changes (SYNTHETIC_FIXTURE)"),
    ("3 Review", "Under review / legacy", "Still PRODUCTION; DEPRECATION_CANDIDATE signal", "Recommendation only; a human decides", "SIGNALS_EVALUATED event"),
    ("4 Deprecate and notify", "Deprecated; consumer notice", "DEPRECATED; consumer usage report; opt-in notice window; brownout", "Business owner decision; notice waiver only by security reviewer with a reason", "Notice issued / waived events"),
    ("5 Decommission", "Decommissioned", "RETIREMENT_IN_PROGRESS: D01-D18", "Plan hash + approvals; revoke identity; cleanup items; delegation chains ended; verification probes", "Per-step events, probes, cleanup records"),
    ("6 Close and preserve", "Retired; preserved", "RETIRED", "Independent validator; closure criteria C1-C15; retirement report, lessons and successor manifest; archive digest", "Closure evidence, report, hash chain"),
    ("7 Respond", "Incident reporting / review", "Incident records (manual, from a safety signal, or retirement failure)", "Open person/signal incidents block closure (C15) until resolved with a review note", "Incident events"),
]

ROADMAP = [
    ("Signed, non-repudiable evidence (NIST direction)", "Needs key management and a separate authorization; the hash chain is tamper-evident only."),
    ("Standards-based revocation propagation (for example shared-signals events across IdPs)", "Not built; revocation is simulated in the local ledger."),
    ("Observed runtime delegation chains", "The audit uses the declared INVOKES graph; runtime observation is not modelled."),
    ("User-identity propagation to tools (Google SAIF)", "Not modelled."),
    ("Mandatory (not opt-in) consumer notice and joint sign-off by policy", "Opt-in keeps existing flows stable; a policy switch could make them mandatory for high-risk agents."),
]

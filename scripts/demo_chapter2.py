"""Part 2 of the ALDW demo video: the FULL lifecycle live (onboarding -> gates -> pilot -> deploy -> run -> emergency suspend -> governed retirement),
the finance-heavy retirement of A001 with consumer acknowledgements and restoration, and the failure / edge-case simulations.
Driven by scripts/make_demo_video.py with DEMO_CHAPTER=2. Synthetic data only; every control shown is enforced server-side by the app."""
import re

CARDS = ("c2intro", "c2outro")
SCENES = [
    dict(id="c2intro", card=True, step="PART 2", title="The full lifecycle, live: from onboarding to retirement",
         bullets=["Register a new agent · pass the gates · run it · suspend it · retire it", "Finance-heavy retirement: dependants, obligations, restoration", "Failure and edge-case scenarios"],
         say=("Part two. Now we run the whole life of an agent, live. We register a brand new agent, pass its gates, deploy it, run it, suspend it in an emergency, and finally retire it. "
              "Then we retire a finance agent that other teams depend on, where people must acknowledge, and money is owed. And we finish with failures and edge cases, because real retirements rarely go perfectly.")),
    dict(id="onboard", step="1 · ONBOARDING", title="Retirement is planned on day one",
         bullets=["Agent owner registers the agent: starts PROPOSED", "Dedicated components, identity, least-privilege grant created from its technology profile", "Dependencies are DECLARED_ONLY until observed", "Retirement policy attached from day one"],
         say=("Onboarding. An agent owner registers a new agent. It starts as proposed, and immediately receives its own identity, a least privilege grant, dedicated components, and a retirement policy. "
              "Notice that we plan the exit at birth. Its dependencies are only declared until runtime observation confirms them, because a declaration is not proof.")),
    dict(id="gates", step="2 · GATES", title="Four human gates, then the signal gate",
         bullets=["Each gate has its own role: validator · security · architecture · business", "Pilot needs validation + security; production needs all four", "PROMOTION_BLOCKED: a new agent has no telemetry yet, so production is refused"],
         say=("The agent moves through development and validation. Each of the four gates needs a different role: the independent validator, the security reviewer, the architecture reviewer, and the business owner. "
              "It enters pilot. Then we try production. All four human gates passed, and still the platform refuses, because the promotion signal says there is no evidence of quality, cost and safety yet. "
              "Good governance can say no even when everyone has signed.")),
    dict(id="deploy", step="3 · DEPLOY AND RUN", title="Deploy through the operator, run through the gateway",
         bullets=["EXEC_OPERATOR deploys a version", "Calls go through the gateway with lifecycle admission", "Real tool-level authorization, deterministic execution (no live model)"],
         say=("A pilot agent can be deployed by the execution operator. Requests go through the gateway, which checks the lifecycle state before admitting anything. "
              "The agent calls its tools through a shared tool layer that authorizes each call. Execution here is deterministic and labelled; no live model inference is used.")),
    dict(id="suspend", step="4 · EMERGENCY SUSPEND", title="Suspension is not retirement",
         bullets=["Reversible, immediate, lifecycle state untouched", "New requests are denied while suspended", "Resume restores service; retirement is a different, governed path"],
         say=("Something looks wrong, so security suspends the agent. Suspension is the emergency brake. It is reversible, it is immediate, and it does not change the lifecycle state. "
              "Watch: the next request is denied. Then the business owner resumes it. Keeping this separate from retirement is deliberate: stopping an agent is easy, retiring it properly is not.")),
    dict(id="retire_new", step="5 · RETIRE THE NEW AGENT", title="Same governed path, even for a pilot",
         bullets=["Footprint → plan → dry run → approvals → execute → verify → independent closure", "Pilot agents are retired with the same evidence", "Dedicated resources go, shared platform components stay"],
         say=("Now the pilot ends. The same governed path applies: footprint, plan, dry run, approvals by role, execution, verification, and closure by an independent validator. "
              "Even for a pilot, the identity is revoked, dedicated resources are cleaned up and verified, and shared platform components are detached, never deleted.")),
    dict(id="finance", step="6 · A FINANCE AGENT PEOPLE DEPEND ON", title="Dependants acknowledge, money is resolved, and retirement can be undone",
         bullets=["A001 Accrual Agent: HIGH risk → three approver roles", "Period-close application depends on it: owners must acknowledge a migration arrangement", "Pending finance obligations resolved before execution", "Restoration: verified archive + brand-new credentials"],
         say=("Now a real business case: the accrual agent. It proposes period end accruals, so finance depends on it. The period close application consumes its output. "
              "The plan is blocked until the owners acknowledge a migration arrangement, in writing. Because the risk is high, three approver roles are required. "
              "Open finance obligations are resolved before anything is switched off. And retirement is not necessarily forever: the archive is verified, and the agent can be restored with brand new credentials, never by reviving the old ones.")),
    dict(id="sims1", step="7 · WHEN THINGS GO WRONG (1/3)", title="Stale approvals, unknown consumers, brownouts, in-flight work",
         bullets=["Approval is valid only for the exact plan", "Unknown dependency → destructive action blocked", "Unexpected caller during brownout → assessment reopens", "In-flight transactions are never cut off"],
         say=("Failures and edge cases. If a dependency changes after approval, the approval goes stale. If we do not know who uses a component, we do not delete it. "
              "If an unexpected caller appears during the brownout, the retirement stops and the assessment reopens, because there is a customer nobody knew about. And work in flight is never cut off.")),
    dict(id="sims2", step="8 · WHEN THINGS GO WRONG (2/3)", title="Legal hold, partial failure, suspension, restoration",
         bullets=["Legal hold: retention overrides disposal", "Partial failure: stop, persist, recover with evidence", "Emergency suspension vs retirement", "Restoration from a verified archive"],
         say=("A legal hold overrides disposal: records are retained, whatever the plan says. A partial failure stops the run, persists what was done, and requires recovery with evidence, never a silent rollback. "
              "We saw suspension earlier, and here restoration again, proving that retirement can be reversed through a controlled path.")),
    dict(id="sims3", step="9 · WHEN THINGS GO WRONG (3/3)", title="Shared credentials and technology profiles",
         bullets=["Shared platform credential: retirement blocked while consumers remain", "Salesforce agent: same governance on another platform", "Shared components are retired only by their own approval"],
         say=("The shared platform credential cannot be retired while other agents still use it. It needs its own separate decision. And the same governance applies on every platform profile, here Salesforce. "
              "Shared infrastructure is the part of retirement that most often hurts the business, and the platform protects it by design.")),
    dict(id="c2outro", card=True, step="PART 2 · CLOSING", title="From onboarding to retirement, every step has an owner and a proof",
         bullets=["Plan the exit at birth", "Gates and signals can say no", "Suspension is not retirement", "Dependants acknowledge, money is resolved, access disappears, evidence remains"],
         say=("That was the full lifecycle. We planned the exit at birth. Gates and signals can say no. Suspension is not retirement. Dependants acknowledged, money was resolved, access disappeared, and evidence remains. "
              "Retirement is not the end of an agent. It is the moment the organization proves it was in control.")),
]


def build_actions(H):
    """H = the helper namespace of make_demo_video (settle, btn, tab, nav, w, flash, scroll_text, scroll_main, safe, approve_all, gen_plan, pick, main, caption, APP)."""
    g = H.__getitem__
    ST = {"nid": None}

    def typed_pick(pg, label, text, opt):
        pg.get_by_role("combobox", name=re.compile(label)).first.click(timeout=30000)
        pg.keyboard.type(text); g("w")(pg, 1)
        pg.get_by_role("option", name=re.compile(opt)).first.click(timeout=30000); g("settle")(pg, 3000)

    def pre_first(pg):
        pg.goto(g("APP"), timeout=120000); pg.wait_for_selector("[data-testid='stMain']", timeout=120000); g("settle")(pg, 6000)

    def onboard(pg):
        w, safe, btn, tab, nav, settle = g("w"), g("safe"), g("btn"), g("tab"), g("nav"), g("settle")
        nav(pg, "build", 4000); w(pg, 3)
        safe("onboard tab", lambda: tab(pg, "Onboard a new agent", 2)); w(pg, 3)
        def fill():
            n = pg.get_by_label("Name"); g("flash")(pg, n); n.fill("Customer Contract Assistant"); n.press("Enter"); settle(pg, 1500)
            typed_pick(pg, "Technology profile", "Custom", "Custom on AI Foundation")
            p = pg.get_by_label("Purpose"); p.fill("Answers contract questions for the legal team"); p.press("Control+Enter"); settle(pg, 1500)
        safe("fill form", fill); w(pg, 3)
        safe("register", lambda: btn(pg, "Register agent (as Agent owner)"))
        safe("registered", lambda: pg.wait_for_function("() => /Registered A[0-9]{3} in state PROPOSED/.test(document.body.innerText)", timeout=45000))
        m = re.search(r"Registered (A\d{3}) in state PROPOSED", g("main")(pg))
        ST["nid"] = m.group(1) if m else None
        print("  new agent:", ST["nid"], flush=True)
        w(pg, 4)

    def gates(pg):
        w, safe, btn, tab, settle = g("w"), g("safe"), g("btn"), g("tab"), g("settle")
        safe("gates tab", lambda: tab(pg, "Gates & transitions", 2)); w(pg, 3)
        for tgt in ("In Development", "Validating"):
            safe("to " + tgt, lambda tgt=tgt: btn(pg, re.compile(rf"→ {tgt}"))); w(pg, 2)
        for _ in range(6):
            safe("gates tab", lambda: tab(pg, "Gates & transitions", 1.2))
            rb = pg.get_by_role("button", name=re.compile(r"^Record as ")).all()
            if not rb:
                break
            g("flash")(pg, rb[0]); rb[0].click(); settle(pg, 3500); w(pg, 2)
        safe("to pilot", lambda: btn(pg, re.compile(r"→ Pilot"))); w(pg, 3)
        safe("try production", lambda: btn(pg, re.compile(r"→ Production"))); w(pg, 3)
        g("scroll_text")(pg, "Signal gate", "start"); w(pg, 8)

    def deploy(pg):
        w, safe, btn, tab, nav, settle = g("w"), g("safe"), g("btn"), g("tab"), g("nav"), g("settle")
        safe("deploy tab", lambda: tab(pg, "Deployments & operations", 2)); w(pg, 3)
        safe("deploy", lambda: btn(pg, "Deploy a version (operator)")); settle(pg, 4000); w(pg, 4)
        nav(pg, "operate", 4000); w(pg, 3)
        safe("run", lambda: btn(pg, "Execute through the gateway")); settle(pg, 3000); w(pg, 6)
        g("scroll_text")(pg, "Tool activity", "start"); w(pg, 8)

    def suspend(pg):
        w, safe, btn, tab, nav = g("w"), g("safe"), g("btn"), g("tab"), g("nav")
        nav(pg, "build", 4000); safe("deploy tab", lambda: tab(pg, "Deployments & operations", 2)); w(pg, 3)
        safe("suspend", lambda: btn(pg, re.compile("Emergency suspend"))); w(pg, 4)
        nav(pg, "operate", 4000)
        safe("run denied", lambda: btn(pg, "Execute through the gateway")); w(pg, 7)
        nav(pg, "build", 4000); safe("deploy tab", lambda: tab(pg, "Deployments & operations", 2))
        safe("resume", lambda: btn(pg, "Resume from suspension")); w(pg, 5)

    def retire_core(pg, agent, acks=False):
        w, safe, btn, nav, settle, main = g("w"), g("safe"), g("btn"), g("nav"), g("settle"), g("main")
        nav(pg, "journey-1", 4500)
        if agent != ST["nid"]:
            safe("pick agent", lambda: typed_pick(pg, "Agent in focus", agent, rf"^{agent}\b"))
        w(pg, 3); g("scroll_main")(pg, 600); w(pg, 5)
        safe("start", lambda: btn(pg, re.compile(rf"Start retirement of {agent}"))); w(pg, 3)
        safe("plan", lambda: g("gen_plan")(pg)); w(pg, 3)
        if acks:
            for _ in range(6):
                a = pg.get_by_role("button", name=re.compile(r"^Acknowledge ")).all()
                if not a:
                    break
                g("flash")(pg, a[0]); a[0].click(); settle(pg, 2500); safe("replan", lambda: g("gen_plan")(pg)); w(pg, 3)
        g("scroll_text")(pg, "Blockers", "start"); w(pg, 5)
        safe("dry run", lambda: btn(pg, "Dry run (0 mutations)")); w(pg, 2)
        safe("approve", lambda: g("approve_all")(pg)); w(pg, 3)
        safe("to 3", lambda: btn(pg, re.compile(r"Continue to stage 3"))); w(pg, 3)
        safe("autoplay", lambda: btn(pg, "Auto-play to verification (demo)", timeout=120000)); settle(pg, 4000)
        safe("verify wait", lambda: pg.wait_for_function("() => document.body.innerText.includes('Execution reached verification')", timeout=120000)); w(pg, 4)
        safe("to 4", lambda: btn(pg, re.compile(r"Continue to stage 4"))); settle(pg, 4000); g("scroll_text")(pg, "Paths probed", "start"); w(pg, 6)
        g("scroll_text")(pg, "Dedicated-component cleanup", "start"); w(pg, 6)
        nav(pg, "journey-5", 4500)
        safe("close", lambda: btn(pg, "Close retirement as independent validator")); settle(pg, 4000)
        g("scroll_text")(pg, "Closure ACCEPTED", "start"); w(pg, 7)

    def retire_new(pg):
        retire_core(pg, ST["nid"] or "A016")

    def finance(pg):
        retire_core(pg, "A001", acks=True)
        w, safe, btn = g("w"), g("safe"), g("btn")
        def restore():
            ex = pg.get_by_text("Restore this agent", exact=False).first; g("flash")(pg, ex); ex.click(); g("settle")(pg, 1500)
            btn(pg, re.compile("Restore agent"))
        safe("restore", restore); w(pg, 7)

    def sims_run(pg, items):
        w, safe, btn, tab, nav, settle = g("w"), g("safe"), g("btn"), g("tab"), g("nav"), g("settle")
        nav(pg, "operate", 4000); safe("sims tab", lambda: tab(pg, "Hands-on simulations", 3))
        for grp, name in items:
            def one():
                pg.get_by_text(grp, exact=True).first.click(); settle(pg, 1500)
                pg.get_by_role("combobox", name=re.compile("Simulation")).click()
                pg.get_by_role("option", name=re.compile("^" + name.replace("_", " "))).first.click(); settle(pg, 1500)
                btn(pg, "Run simulation", timeout=90000); settle(pg, 3000)
                pg.wait_for_function("(n) => document.body.innerText.includes(n + ': ')", arg=name, timeout=60000)
                g("scroll_text")(pg, name + ": ", "start")
            safe(name, one); w(pg, 6)

    A = {
        "onboard": onboard, "gates": gates, "deploy": deploy, "suspend": suspend, "retire_new": retire_new, "finance": finance,
        "sims1": lambda pg: sims_run(pg, [("Governance controls", "stale_approval"), ("Governance controls", "unknown_dependency"), ("Governance controls", "brownout_unexpected_consumer"), ("Governance controls", "in_flight_transaction")]),
        "sims2": lambda pg: sims_run(pg, [("Governance controls", "legal_hold"), ("Governance controls", "partial_failure"), ("Governance controls", "emergency_suspension"), ("Governance controls", "restoration")]),
        "sims3": lambda pg: sims_run(pg, [("Platform components", "shared_platform_credential_blocked"), ("Technology profiles", "salesforce_agent_retirement")]),
    }
    return A, {"onboard": pre_first}

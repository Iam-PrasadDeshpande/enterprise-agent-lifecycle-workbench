# Retirement practices aligned with industry and research guidance (v0.5 addition)

Source: a 2026-12-02 review of OpenAI, Anthropic, Google, NIST, OWASP, AWS, Okta, IBM and arXiv/Stanford material. **Evidence is search excerpts only** (see `ui/practices.py::HONESTY`); no full document was read except where the source register shows VERIFIED_PAGE_READ. No Stanford publication on agent decommissioning was found. Nothing here claims compliance with any framework.

## Added (all synthetic / simulated; nothing is sent anywhere)
| Practice | Module | Mechanism | Closure |
|---|---|---|---|
| Post-deployment report, knowledge handover, successor manifest (Anthropic, Okta) | `aldw/handover.py` | report generated at closure (`RPT-<rid>`), owner/reviewer lessons, machine-readable manifest `aldw.retirement-manifest/1`, evidence event | - |
| Consumer notice before retirement (Anthropic docs, AWS) | `aldw/notice.py` | usage report (consumers + synthetic usage); **opt-in** notice window enforced in `retire.run` against the simulated clock; waiver only by SECURITY_REVIEWER with a reason | - |
| Delegation chains / permission creep (sprawl papers) | `aldw/delegation.py` | callers, callees, inherited tool reach, chains deeper than one hop; preview in `plan.delegation_audit` | **C14** |
| Response: incident reporting and review (Chan et al.) | `aldw/incident.py` | manual, from a SAFETY_REVIEW signal (a human chooses), or engine-recorded on retirement failure; resolution needs a review note | **C15** (person/signal incidents block; engine-recorded ones do not) |

Existing flows are unchanged: notice is opt-in, and C14/C15 are met by default. API: `/notice/{agent}/usage`, `/retirements/{rid}/notice[/waive]`, `/chains/{agent}`, `/incidents`, `/incidents/{id}/resolve`, `/retirements/{rid}/report[/lesson]`.

## UI
* **Reference → Research & standards → Industry practices & sources**: core-lifecycle summary (7 stages, industry term → ALDW state/controls/evidence), the source table with status and caveat, expandable detail per source, and the not-built roadmap.
* **Retirement journey stage 2**: usage, delegation chains, notice. **Stage 5**: report, lessons, incidents, closure criteria C1–C15. **Build → Operations & economics**: incidents.

## Not built (roadmap)
Signed non-repudiable evidence; standards-based revocation propagation across IdPs; observed runtime delegation; user-identity propagation to tools; mandatory (policy-driven) notice and sign-off.

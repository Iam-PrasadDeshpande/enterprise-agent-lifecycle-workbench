# Industry comparison (documentation-level only)

Based solely on the verified page extracts; no tenant/product behaviour was tested. Blank/“not read” means no claim.

| Capability | AWS (R01/R02/R17) | Microsoft (R05) | Google (R06/R07) | SAP (R08) | ALDW v0.2 (implemented & tested locally) |
|---|---|---|---|---|---|
| Documented owner + lifecycle states | Yes – states and transition criteria (R01/R02) | Ownership assignment/reassignment (R05) | Registry metadata (R06, partial) | not read | Owner fields + 8-state agent SM with role/gate rules |
| Version-scoped removal | DeleteAgentRuntime accepts a version qualifier, returns 202 + status (R17) | not stated in extract | not stated in extract | not read | VERSION and DEPLOYMENT scopes; V1 retired, V2 untouched |
| Delete with recovery window | not in extract | 30-day recovery, restore, permanent delete (R05) | not in extract | not read | Archive + restoration + separate purge (purge only on synthetic fixtures) |
| Block/suspend without delete | emergency termination switch (R02) | block/unblock (R05) | – | not read | Suspension flag + admission close; distinct from retirement |
| Shared components / connected services | decommissioning dependency analysis (R02) | agent actions don't necessarily revoke connected-service permissions; shared MCP servers separate (R05) | – | not read | Shared → RETAIN/DETACH; explicit grant revocation; component scope separate |
| Dependency evidence | registry feeds dependency analysis (R02) | – | registry relationships (R06 partial) | not read | Typed graph, declared vs observed, scoped completeness |
| Emergency/identity revocation | revoke permissions + halt (R02) | – | agent identity (R07 nav only) | not read | Grant+token revocation enforced at MCP/worker/gateway |

**Interpretation limits.** This is a documentation comparison, not a feature audit. ALDW is a local reference implementation using synthetic data; it is not claimed to match, certify against, or interoperate with any vendor product.

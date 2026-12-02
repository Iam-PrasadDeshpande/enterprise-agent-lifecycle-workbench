# Diagram boundaries and mobile layout (v0.5.1)

## Diagram vocabulary (`ui/diagrams.py`)
Every diagram is built from the same boundary kinds, each a labelled cluster with a bold name and a small tag saying what the boundary means:

| Boundary | Look | Tag | Used for |
|---|---|---|---|
| Control plane | solid blue | TRUSTED · authority lives here | API, retirement engine, evidence, cockpit & control plane lanes |
| Presentation | solid grey | NO AUTHORITY · displays and asks | UI, advisor |
| Runtime sandbox | solid green | EXECUTED LOCALLY · sandbox | gateway, workers, MCP |
| Modelled platforms | **dashed amber** | MODELLED · NOT LIVE · live interfaces reached: 0 | SAP, Salesforce, AI Foundation, AWS, GCP |
| Shared components | solid blue | detached, never deleted · used by other agents | shared credentials, gateway |
| Dedicated components | solid green | retired together with the agent | agent-owned components |
| Outside the system | dashed grey | OUTSIDE THE SYSTEM | people, dependants |

Edges: solid = call/control, dashed = read/data/uses, red dashed = agent-to-agent, bold amber = crosses a boundary / selected path. A legend is rendered under every diagram (`D.legend_html()` via `U.diagram`).

## Mobile
* Detection: request User-Agent (`U.is_mobile()`), override with `?m=1` / `?m=0`. Sidebar is `auto` (collapsed on phones).
* Diagrams: `vertical=True` lays out top-to-bottom, collapses the 15-agent landscape to technology groups plus the selected agent, and stacks cluster members in one column; the chart scrolls sideways at a legible minimum width ("swipe to pan").
* CSS: smaller title/eyebrow/banner, no fixed card height, 44px full-width buttons, wrapping button text, scrollable tabs/tables, metrics two per row (`U.kpis`).
* Check: `scripts/mobile_scan.py <url>` (390px, iPhone UA) scans every page and tab for horizontal overflow and exceptions. Result at this change: no page overflow, no exceptions (Vega chart internals are reported as false positives).

# UX expert review v2 — ALDW cockpit (v0.5.x: operations & economics, identity, practices, diagrams, mobile)

**Reviewer disclosure.** Structured heuristic and accessibility evaluation performed by the implementer in a UX-reviewer role, backed by **measured checks** (`scripts/ux_audit.py`, `scripts/mobile_scan.py`) and recorded walkthroughs of the live app (demo video). It is **not** an independent specialist review and **no usability test with real users** was done. Mobile was tested by Chromium device emulation (390x844, iPhone user agent), not on physical devices or Safari. Builds on `UX_EXPERT_REVIEW.md` (v0.3, desktop only).

**Method.** Nielsen's 10 heuristics; WCAG 2.2 AA spot checks (headings, names, contrast, text size, target size, text alternatives); task walk-throughs of the hardest journeys (onboard → pilot → retire; owner leaves → recertify; finance retirement with dependants); phone-width scan of all 11 pages and every tab.

## Measured before / after
| Check | Before | After |
|---|---|---|
| Pages with exactly one `<h1>` | 0 / 11 (title was a `div`) | **11 / 11** |
| Heading hierarchy | h1 absent, sections jump to h4 | h1 → h2 sections |
| Text smaller than 12 px (elements) — desktop / phone | 110 / 112 | **0 / 0** |
| Colour contrast of design tokens (AA 4.5:1) | 1 fail (warning/demo badge 4.24) | **0 fails** (5.43) |
| Diagrams with a text alternative | 0 | **all** (expander "Text description of this diagram") |
| Horizontal page overflow (desktop, phone) | 0 | 0 |
| Phone targets below 44 px | 92 / 115 | 53 / 98 (remainder are Streamlit library controls: dataframe toolbar, tab scroll arrows) |
| Controls without an accessible name | 0 | 0 |

## Findings and disposition
| # | Heuristic / WCAG | Finding (evidence) | Sev | Disposition |
|---|---|---|---|---|
| V2-1 | WCAG 1.3.1, 2.4.6 | Page title rendered as a `div`; no h1; section headings were h4 (screen-reader landmarks missing) | P1 | **Fixed**: `h1.ttl`; sections h2 with a normalised size |
| V2-2 | WCAG 1.4.4 / legibility | Eyebrow, badges, pills, step chips, footer and legend were 10.9–11.8 px; phone overrides went down to 9.6 px | P1 | **Fixed**: floor 12 px on desktop and phone |
| V2-3 | WCAG 1.4.3 | Warning/demo badge white on `#b26a00` = 4.24:1 | P2 | **Fixed**: `#9a5b00` (5.43:1) |
| V2-4 | WCAG 1.1.1 | Graphviz diagrams were images with no text alternative | P1 | **Fixed**: generated plain-text description (boundaries with meaning, elements, connection count) |
| V2-5 | Visibility / recognition (mobile) | The sidebar is collapsed on phones with only a small » icon: a first-time visitor cannot find the journey | P1 | **Fixed**: phone-only hint under the title; sidebar `auto` |
| V2-6 | Error prevention / help | Disabled buttons (dry run, reassign, recertify, approve, run, auto-play, deploy, suspend, sign-off) gave no reason | P2 | **Fixed**: `help=` tooltips naming the missing prerequisite |
| V2-7 | Visibility of system status | Auto-play (several seconds) and Run simulation gave no progress message | P2 | **Fixed**: `st.spinner` with what is happening |
| V2-8 | Task fit / information scent | Operate had 6 tabs ordered by implementation age; economics and identity (newest, most relevant to owners) were last | P2 | **Fixed**: order is act → simulate → economics → identity → dependencies → assurance |
| V2-9 | WCAG 2.5.8 / ergonomics | Phone tabs, expanders and inputs below 44 px; heading "link" icons (16 px) as stray targets | P2 | **Fixed** where under our control (min 44 px, anchors hidden); library controls remain |
| V2-10 | Consistency | Diagram boundaries were not uniform | P1 | **Fixed earlier** (boundary vocabulary + legend, see `DIAGRAM_AND_MOBILE_STANDARDS.md`) |
| V2-11 | Match with real world | Business message (retirement is not only technical) was implicit | P2 | **Addressed in the demo video** (3 parts, 27 min) and the Industry practices tab; no UI change |
| V2-12 | Error prevention | Destructive-ish buttons (Cancel retirement, Owner leaves) act immediately, no confirmation | P3 | **Accepted**: demo sandbox, reversible by Reset; a production build should confirm |
| V2-13 | WCAG 1.1.1 / 4.1.2 | Streamlit dataframes render to canvas; not screen-reader navigable | P2 | **Open (library limit)**; key facts are repeated as text in captions and the diagram descriptions; CSV download exists |
| V2-14 | Recognition / cognitive load | Architecture has 7 tabs, Build 5, Operate 6 | P3 | **Open**: grouped by task, scrollable on phones; consider progressive disclosure |
| V2-15 | Performance | Cold first load 6–10 s on the hosted app (Streamlit) | P3 | **Open** (platform); loading states are shown |

## Residual UX risks (honest)
* No usability test with real users; the findings come from heuristics and measurements.
* Phone behaviour verified in emulation only.
* Wide diagrams on phones need a sideways swipe (hinted); text size was prioritised over fitting the whole diagram.
* Streamlit reruns re-render diagrams and charts on every interaction.
* Harness timing: browser checks now wait for expected text instead of fixed pauses (flaky reads were found while re-testing).

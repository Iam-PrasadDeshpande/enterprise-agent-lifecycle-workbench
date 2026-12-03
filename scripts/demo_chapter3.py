"""Part 3 of the ALDW demo video: the same app on a phone (390x844, iPhone user agent). Driven by make_demo_video.py with DEMO_CHAPTER=3 DEMO_MOBILE=1.
Message: approvers can act from anywhere; diagrams switch to a vertical layout and keep their trust boundaries."""
import re

SCENES = [
    dict(id="m_home", step="PART 3 · MOBILE", title="Approvers can act from a phone",
         bullets=["Responsive layout · two metrics per row · 44px touch targets"],
         say=("Retirement decisions do not wait for a laptop. On a phone, the same cockpit adapts: the sidebar collapses, metrics sit two per row, buttons are large enough to tap, "
              "and tables and tabs scroll sideways. An owner can review the advisor's answer and sign off from anywhere.")),
    dict(id="m_arch", step="PART 3 · MOBILE", title="Diagrams keep their boundaries on a small screen",
         bullets=["Vertical layout · agents grouped by technology · swipe to pan"],
         say=("The architecture diagram switches to a vertical layout. The fifteen agents collapse into technology groups, while the trust boundaries stay: control plane, runtime sandbox, "
              "and the dashed, modelled platforms that are never contacted. Swipe sideways to pan, and a legend explains every line.")),
    dict(id="m_j1", step="PART 3 · MOBILE", title="The retirement footprint, in your pocket",
         bullets=["Dedicated vs shared components · dependants listed"],
         say=("And the retirement footprint: what goes with the agent, what stays because others share it, and who depends on it. "
              "The decision stays human, and the evidence is the same, whatever device you use.")),
]


def build_actions(H):
    g = H.__getitem__

    def home(pg):
        w, settle = g("w"), g("settle")
        pg.goto(g("APP"), timeout=120000); pg.wait_for_selector("[data-testid='stMain']", timeout=120000); settle(pg, 6000)
        g("scroll_main")(pg, 250); w(pg, 4)
        g("safe")("chip", lambda: g("btn")(pg, re.compile(r"Retire A012 and show what shared")))
        w(pg, 3); g("scroll_main")(pg, 700); w(pg, 5); g("scroll_main")(pg, 1300); w(pg, 5)

    def arch(pg):
        w, settle = g("w"), g("settle")
        pg.goto(g("APP") + "architecture", timeout=120000); pg.wait_for_selector("[data-testid='stMain']", timeout=120000); settle(pg, 7000)
        g("scroll_main")(pg, 700); w(pg, 7); g("scroll_main")(pg, 1000); w(pg, 7)

    def j1(pg):
        w, settle = g("w"), g("settle")
        pg.goto(g("APP") + "journey-1", timeout=120000); pg.wait_for_selector("[data-testid='stMain']", timeout=120000); settle(pg, 8000)
        g("scroll_text")(pg, "Dedicated", "start"); w(pg, 6); g("scroll_main")(pg, 1500); w(pg, 6)

    return {"m_home": home, "m_arch": arch, "m_j1": j1}, {}

"""ALDW-X32: architecture diagrams follow one boundary vocabulary (named, tagged clusters), carry a legend, and have a phone (vertical) layout."""
import os, sys
import pytest
from fastapi.testclient import TestClient
from aldw.api import create_app

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "ui"))
import diagrams as D


@pytest.fixture
def data(tmp_path):
    app = create_app(tmp_path / "a.db")
    c, keys = TestClient(app), {v: k for k, v in app.state.platform.keys.items()}
    h = {"X-ALDW-Key": keys["auditor"]}
    return c.get("/estate", headers=h).json(), c.get("/agents/A012/footprint", headers=h).json(), c.get("/retirements", headers=h).json()


def balanced(dot): return dot.count("{") == dot.count("}")


@pytest.mark.ac("ALDW-X32")
def test_every_diagram_uses_named_tagged_boundaries(data):
    est, fp, _ = data
    flow = D.flow()
    for title in ("PEOPLE (DEMO PERSONAS)", "PRESENTATION", "CONTROL PLANE", "RUNTIME SANDBOX", "AGENT PLATFORMS"):
        assert title in flow
    assert "NOT LIVE" in flow and "NO AUTHORITY" in flow and "TRUSTED" in flow and "EXECUTED LOCALLY" in flow and "OUTSIDE THE SYSTEM" in flow
    land = D.landscape(est, "A012")
    assert "AGENT PLATFORMS" in land and "MODELLED" in land and "SHARED PLATFORM COMPONENTS" in land and "AGENTS" in land
    foot = D.footprint(fp)
    assert "DEDICATED COMPONENTS" in foot and "SHARED COMPONENTS" in foot and "never deleted" in foot and "retired together with the agent" in foot
    lanes = D.lanes("Agent runtime")
    for title in ("COCKPIT &amp; CONTROL PLANE", "RUNTIME SANDBOX", "MODELLED PLATFORMS &amp; DATA"):
        assert title in lanes
    assert "crosses a boundary" in lanes
    for dot in (flow, land, foot, lanes):
        assert balanced(dot) and dot.startswith("digraph") and "http" not in dot


@pytest.mark.ac("ALDW-X32")
def test_phone_layout_is_vertical_and_collapses_the_agent_landscape(data):
    est, fp, _ = data
    desk, mob = D.landscape(est, "A012"), D.landscape(est, "A012", vertical=True)
    assert "rankdir=LR" in desk and "rankdir=TB" in mob
    assert len(mob) < len(desk) and mob.count('"A0') < desk.count('"A0')
    assert "T_SAP" in mob and "(selected)" in mob and balanced(mob)
    assert "rankdir=TB" in D.footprint(fp, vertical=True) and "rankdir=LR" in D.footprint(fp)
    assert "style=invis" in D.footprint(fp, vertical=True)                     # members stacked in one column
    assert balanced(D.landscape(est, None, vertical=True)) and balanced(D.footprint(fp, vertical=True))


@pytest.mark.ac("ALDW-X32")
def test_legend_names_every_boundary_and_edge_style():
    html = D.legend_html()
    for t in ("Control plane (trusted)", "Runtime sandbox (executed locally)", "Modelled platform (not live)", "Shared (stays)", "Outside the system", "agent-to-agent call", "crosses a boundary"):
        assert t in html


@pytest.mark.ac("ALDW-X32")
def test_every_diagram_has_a_plain_text_alternative(data):
    est, fp, _ = data
    for dot in (D.flow(), D.landscape(est, "A012"), D.landscape(est, None, vertical=True), D.footprint(fp), D.lanes("Agent runtime")):
        txt = D.describe(dot)
        assert "**Elements (" in txt and "**Connections**" in txt
    assert "CONTROL PLANE" in D.describe(D.flow()) and "MODELLED" in D.describe(D.flow())

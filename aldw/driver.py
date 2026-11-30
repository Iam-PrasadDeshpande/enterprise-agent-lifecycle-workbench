"""Scripted drivers shared by the scenario laboratory and tests (persona actors are DEMO identities)."""
from __future__ import annotations
from .seed import PERSONAS
from . import retire as R

A001_ACK = [("EXT-CLOSE", "A001"), ("EXT-CLOSE", "COMP-ART-A001")]


def actor(key, demo=True):
    return {"name": key, "roles": PERSONAS[key]["roles"], "demo": demo}


def drive_retirement(s, env, scope, target, reason="scenario", replacement=None, ack=()):
    rid = R.request(s, actor("owner.finance"), scope, target, reason, replacement)
    for src, tgt in ack:
        R.ack_consumer(s, actor("owner.finance"), src, tgt, "manual SOP / consumer notified")
    R.assess(s, actor("exec.operator"), rid)
    approve_all(s, rid)
    return rid


def approve_all(s, rid):
    for who in ("owner.finance", "sec.reviewer", "change.approver", "component.owner"):
        if s.data("retirement", rid)["state"] != "AWAITING_APPROVAL":
            break
        try:
            R.approve(s, actor(who), rid)
        except Exception:
            pass


def run_to_closure(s, env, rid, resolve_obligations=True):
    ex = actor("exec.operator")
    out = R.run(s, ex, rid, env)
    guard = 0
    while out.get("waiting") and guard < 6:
        guard += 1
        if out["waiting"] == "BROWNOUT_IN_PROGRESS":
            s.advance_days(s.policy()["brownout_days"] + 1)
        elif out["waiting"] == "OBLIGATIONS_OPEN":
            if not resolve_obligations:
                return out
            for o in s.list("obligation"):
                if o["status"] == "PENDING":
                    R.resolve_obligation(s, actor("owner.finance"), o["id"], "TRANSFERRED_TO_REPLACEMENT")
        out = R.run(s, ex, rid, env)
    return out

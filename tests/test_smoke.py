from tests.conftest import *
from aldw.driver import *
from aldw import retire as R

A001_ACK = [("EXT-CLOSE", "A001"), ("EXT-CLOSE", "COMP-ART-A001")]

def test_smoke_a001_full_retirement(world, env):
    s = world
    rid = drive_retirement(s, env, "AGENT", "A001", ack=A001_ACK)
    out = run_to_closure(s, env, rid)
    print(out, R.steps_status(s, rid))
    assert out["state"] == "VERIFYING", out
    clo = R.close(s, actor("validator.indep"), rid, env)
    assert clo["accepted"]
    assert s.data("agent", "A001")["lifecycle_state"] == "RETIRED"
    assert s.data("agent", "A002")["lifecycle_state"] == "PRODUCTION"

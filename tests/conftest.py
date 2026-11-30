import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from aldw.seed import seed
from aldw.runtime import LocalSandboxAdapter
from aldw import retire as R
from aldw.driver import actor, drive_retirement, run_to_closure, approve_all, A001_ACK


@pytest.fixture
def A():
    return actor


@pytest.fixture
def world(tmp_path):
    return seed(str(tmp_path / "w.db"))


@pytest.fixture
def env(world):
    return R.Env(world, LocalSandboxAdapter(world, "INPROC"))

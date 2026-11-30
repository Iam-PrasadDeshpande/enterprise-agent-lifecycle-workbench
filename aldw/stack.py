"""Starts the real local stack: shared MCP server process + one worker process per deployment (+ optional API).
Used by integration tests and scripts/run_stack.py. Local only (127.0.0.1)."""
from __future__ import annotations
import subprocess, sys, time, os
from pathlib import Path
from .runtime import free_port, port_open, LocalSandboxAdapter
from .seed import seed
from .store import Store

ROOT = Path(__file__).resolve().parent.parent


class Stack:
    def __init__(self, db_path):
        self.db = str(db_path)
        self.mcp_port = free_port()
        self.mcp_url = f"http://127.0.0.1:{self.mcp_port}/mcp"
        self.mcp = None
        self.api = None
        self.api_port = None
        self.store = None

    def start(self, with_api=False):
        Path(self.db).parent.mkdir(parents=True, exist_ok=True)
        s = Store(self.db)          # create schema first so the MCP server can open it
        self.mcp = subprocess.Popen([sys.executable, "-m", "aldw.mcp_server", "--db", self.db, "--port", str(self.mcp_port)],
                                    cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            if port_open(self.mcp_port):
                break
            time.sleep(0.1)
        self.store = seed(self.db, mode="PROCESS", mcp_url=self.mcp_url, start=True)
        if with_api:
            self.api_port = free_port()
            env = dict(os.environ, ALDW_DB=self.db, ALDW_MODE="PROCESS", ALDW_MCP_URL=self.mcp_url)
            self.api = subprocess.Popen([sys.executable, "-m", "uvicorn", "aldw.api:app_factory", "--factory", "--host", "127.0.0.1", "--port", str(self.api_port), "--log-level", "warning"],
                                        cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                if port_open(self.api_port):
                    break
                time.sleep(0.1)
        return self

    def stop(self):
        for d in (self.store.list("deployment") if self.store else []):
            try:
                if d.get("pid"):
                    LocalSandboxAdapter(self.store, "PROCESS").stop_deployment(d["id"])
            except Exception:
                pass
        for p in (self.api, self.mcp):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:
                    p.kill()

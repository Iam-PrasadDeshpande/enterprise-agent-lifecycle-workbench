"""Independently observable worker process: HTTP endpoint (direct invocation) + queue poller + heartbeat.
Run: python -m aldw.worker --db DB --deployment DEP --port N [--mcp-url URL]"""
from __future__ import annotations
import argparse, json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .domain import Denied
from .store import Store
from . import runtime


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True); ap.add_argument("--deployment", required=True)
    ap.add_argument("--port", type=int, required=True); ap.add_argument("--mcp-url")
    a = ap.parse_args()
    store = Store(a.db)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *x): pass
        def _send(self, code, obj):
            b = json.dumps(obj, default=str).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path == "/health":
                d = store.data("deployment", a.deployment)
                self._send(200, {"ok": True, "pid": os.getpid(), "deployment": a.deployment, "agent": d["agent_id"], "desired": d["desired_state"]})
            else: self._send(404, {})
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0); body = json.loads(self.rfile.read(n) or b"{}")
            tok = (self.headers.get("Authorization") or "").replace("Bearer ", "")
            try:
                self._send(200, runtime.direct_invoke(store, a.deployment, tok, body.get("mode", "DETERMINISTIC"), mcp_url=a.mcp_url, layer="WORKER-HTTP"))
            except Denied as e: self._send(403, {"code": e.code, "msg": e.msg})
            except Exception as e: self._send(500, {"code": "ERROR", "msg": type(e).__name__})

    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def loop():
        while True:
            try:
                store.update("deployment", a.deployment, observed_at=store.now().isoformat(), heartbeat=time.time())
                job = runtime.claim_job(store, a.deployment)
                if job: runtime.process_job(store, job, a.mcp_url)
            except Exception: pass
            time.sleep(0.3)
    loop()

if __name__ == "__main__":
    main()

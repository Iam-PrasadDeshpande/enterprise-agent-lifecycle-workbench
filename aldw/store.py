"""SQLite persistence: generic versioned object store (optimistic locking), resource locks,
idempotency keys, workflow steps, job queue, observations and a hash-chained evidence log.
NOTE: an ordinary SQLite file is NOT immutable; the hash chain is tamper-EVIDENT only to a verifier
holding an out-of-band copy of the head hash (see evidence.py)."""
from __future__ import annotations
import hashlib, json, sqlite3, threading, uuid, re
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from .domain import Denied, DEFAULT_POLICY

SCHEMA = """
CREATE TABLE IF NOT EXISTS objects(kind TEXT, id TEXT, version INTEGER, data TEXT, PRIMARY KEY(kind,id));
CREATE TABLE IF NOT EXISTS locks(resource TEXT PRIMARY KEY, owner TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS idem(key TEXT PRIMARY KEY, result TEXT);
CREATE TABLE IF NOT EXISTS steps(op_id TEXT, step TEXT, seq INTEGER, status TEXT, intent TEXT, result TEXT, attempts INTEGER DEFAULT 0, updated TEXT, PRIMARY KEY(op_id,step));
CREATE TABLE IF NOT EXISTS queue(job_id TEXT PRIMARY KEY, deployment TEXT, payload TEXT, status TEXT, result TEXT, source TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS obs(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, caller TEXT, target TEXT, tool TEXT, outcome TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT, body TEXT, prev_hash TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""
SECRET_KEY_PAT = re.compile(r"(?i)secret|password|api_?key|^token$|bearer|authorization")
SECRET_VAL_PAT = re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}|(?i:bearer\s+\S{12,})|aldwtok\.[A-Za-z0-9_\-\.]{10,}")


def redact(o):
    if isinstance(o, dict):
        return {k: ("[REDACTED]" if SECRET_KEY_PAT.search(str(k)) else redact(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [redact(x) for x in o]
    if isinstance(o, str):
        return SECRET_VAL_PAT.sub("[REDACTED]", o)
    return o


def canon(o) -> str:
    return json.dumps(o, sort_keys=True, separators=(",", ":"), default=str)


class Store:
    def __init__(self, path: str):
        self.path = str(path)
        self._tl = threading.local()
        self._c().executescript(SCHEMA)
        if not self.meta("clock"):
            self.set_meta("clock", "2026-11-02T08:00:00+00:00")   # SIMULATED business calendar
        if not self.get("policy", "active"):
            self.put("policy", "active", dict(DEFAULT_POLICY))

    # ---- connection (one per thread; autocommit, explicit BEGIN IMMEDIATE for writers) ----
    def _c(self) -> sqlite3.Connection:
        c = getattr(self._tl, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None, check_same_thread=False)
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA busy_timeout=30000")
            self._tl.c = c
        return c

    @contextmanager
    def tx(self):
        c = self._c()
        if getattr(self._tl, "depth", 0) > 0:
            self._tl.depth += 1
            try:
                yield c
            finally:
                self._tl.depth -= 1
            return
        c.execute("BEGIN IMMEDIATE")
        self._tl.depth = 1
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
        finally:
            self._tl.depth = 0

    # ---- simulated clock ----
    def meta(self, k):
        r = self._c().execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else None

    def set_meta(self, k, v):
        self._c().execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))

    def now(self) -> datetime:
        return datetime.fromisoformat(self.meta("clock"))

    def advance_days(self, days: float) -> datetime:
        n = self.now() + timedelta(days=days)
        self.set_meta("clock", n.isoformat())
        return n

    def policy(self) -> dict:
        return self.get("policy", "active")["data"]

    # ---- objects ----
    def get(self, kind, id):
        r = self._c().execute("SELECT version,data FROM objects WHERE kind=? AND id=?", (kind, id)).fetchone()
        if not r:
            return None
        return {"version": r[0], "data": json.loads(r[1]), "id": id, "kind": kind}

    def data(self, kind, id):
        o = self.get(kind, id)
        if not o:
            raise Denied("NOT_FOUND", f"{kind}/{id}")
        return o["data"]

    def put(self, kind, id, data, expected_version=None):
        """Create (expected_version None) or update with optimistic locking. Returns new version."""
        with self.tx() as c:
            r = c.execute("SELECT version FROM objects WHERE kind=? AND id=?", (kind, id)).fetchone()
            if r is None:
                if expected_version not in (None, 0):
                    raise Denied("VERSION_CONFLICT", f"{kind}/{id} missing")
                c.execute("INSERT INTO objects VALUES(?,?,?,?)", (kind, id, 1, canon(data)))
                return 1
            if expected_version is not None and r[0] != expected_version:
                raise Denied("VERSION_CONFLICT", f"{kind}/{id} expected v{expected_version} found v{r[0]}")
            c.execute("UPDATE objects SET version=version+1,data=? WHERE kind=? AND id=?", (canon(data), kind, id))
            return r[0] + 1

    def update(self, kind, id, **changes):
        with self.tx():
            o = self.get(kind, id)
            if not o:
                raise Denied("NOT_FOUND", f"{kind}/{id}")
            o["data"].update(changes)
            self.put(kind, id, o["data"], o["version"])
            return o["data"]

    def delete(self, kind, id):
        self._c().execute("DELETE FROM objects WHERE kind=? AND id=?", (kind, id))

    def list(self, kind, **flt):
        out = []
        for id, v, d in self._c().execute("SELECT id,version,data FROM objects WHERE kind=? ORDER BY id", (kind,)).fetchall():
            d = json.loads(d)
            if all(d.get(k) == v2 for k, v2 in flt.items()):
                d["_v"] = v
                d.setdefault("id", id)
                out.append(d)
        return out

    # ---- locks / idempotency ----
    def lock(self, resources, owner):
        with self.tx() as c:
            for r in resources:
                row = c.execute("SELECT owner FROM locks WHERE resource=?", (r,)).fetchone()
                if row and row[0] != owner:
                    raise Denied("RESOURCE_LOCKED", f"{r} held by {row[0]}")
            for r in resources:
                c.execute("INSERT OR REPLACE INTO locks VALUES(?,?,?)", (r, owner, self.now().isoformat()))

    def unlock(self, owner):
        self._c().execute("DELETE FROM locks WHERE owner=?", (owner,))

    def lock_owner(self, resource):
        r = self._c().execute("SELECT owner FROM locks WHERE resource=?", (resource,)).fetchone()
        return r[0] if r else None

    def locks(self):
        return [{"resource": a, "owner": b} for a, b in self._c().execute("SELECT resource,owner FROM locks")]

    def idem_get(self, key):
        r = self._c().execute("SELECT result FROM idem WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r else None

    def idem_put(self, key, result):
        self._c().execute("INSERT OR IGNORE INTO idem VALUES(?,?)", (key, canon(result)))

    # ---- observations (runtime-observed calls; used for declared-vs-observed reconciliation) ----
    def observe(self, caller, target, tool, outcome, detail=""):
        self._c().execute("INSERT INTO obs(at,caller,target,tool,outcome,detail) VALUES(?,?,?,?,?,?)",
                          (self.now().isoformat(), caller, target, tool, outcome, str(redact(detail))[:300]))

    def observations(self, **flt):
        q, a = "SELECT seq,at,caller,target,tool,outcome,detail FROM obs", []
        if flt:
            q += " WHERE " + " AND ".join(f"{k}=?" for k in flt)
            a = list(flt.values())
        return [dict(zip(("seq", "at", "caller", "target", "tool", "outcome", "detail"), r))
                for r in self._c().execute(q + " ORDER BY seq", a).fetchall()]

    # ---- evidence chain ----
    def event(self, *, op="-", actor="system", role="-", resource="-", action, before=None, after=None, result="OK",
              klass="EXECUTED_LOCAL_SANDBOX", plan=None, adapter="local-sandbox/1", verification=None, error=None,
              corr=None, extra=None):
        with self.tx() as c:
            prev = c.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            prev = prev[0] if prev else "GENESIS"
            body = redact({"event_id": "EV-" + uuid.uuid4().hex[:12], "operation_id": op, "resource": resource,
                           "actor": actor, "role": role, "ts_utc_real": datetime.now(timezone.utc).isoformat(),
                           "sim_time": self.now().isoformat(), "plan_version": plan,
                           "policy_version": self.policy().get("policy_version"), "before": before, "action": action,
                           "result": result, "after": after, "adapter": adapter, "verification": verification,
                           "error": error, "correlation_id": corr or op, "classification": klass, "extra": extra})
            h = hashlib.sha256((prev + canon(body)).encode()).hexdigest()
            c.execute("INSERT INTO events(event_id,body,prev_hash,hash) VALUES(?,?,?,?)", (body["event_id"], canon(body), prev, h))
            return body["event_id"]

    def events(self, **flt):
        out = []
        for seq, b, p, h in self._c().execute("SELECT seq,body,prev_hash,hash FROM events ORDER BY seq").fetchall():
            b = json.loads(b)
            if all(b.get(k) == v for k, v in flt.items()):
                out.append({"seq": seq, **b, "prev_hash": p, "hash": h})
        return out

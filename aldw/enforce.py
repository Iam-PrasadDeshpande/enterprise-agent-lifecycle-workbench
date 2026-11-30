"""Identity, delegated tokens and the single admission decision used by gateway, worker and MCP tool layer.
Tokens are HMAC-signed local demo tokens (NOT an enterprise IdP). The token secret lives in a key file
next to the DB and is never written to events/evidence."""
from __future__ import annotations
import base64, hashlib, hmac, json, os, uuid
from pathlib import Path
from .domain import Denied, ADMITTING_AGENT_STATES
from .store import Store

PREFIX = "aldwtok."

def _secret(store: Store) -> bytes:
    env = os.environ.get("ALDW_SECRET")
    if env: return env.encode()
    p = Path(store.path + ".key")
    if not p.exists(): p.write_text(uuid.uuid4().hex + uuid.uuid4().hex)
    return p.read_text().encode()

def issue_token(store: Store, identity_id: str, ttl_days: float = 30) -> str:
    ident = store.data("identity", identity_id)
    grant = store.data("grant", ident["grant"])
    if ident["status"] != "ACTIVE" or grant["status"] != "ACTIVE":
        raise Denied("GRANT_NOT_ACTIVE", f"{identity_id}/{ident['grant']}")
    jti = "TK-" + uuid.uuid4().hex[:10]
    payload = {"sub": identity_id, "grant": ident["grant"], "jti": jti, "exp": (store.now().timestamp() + ttl_days * 86400)}
    store.put("token", jti, {"id": jti, "identity": identity_id, "status": "ACTIVE", "issued": store.now().isoformat(), "payload": payload})
    b = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig = hmac.new(_secret(store), b.encode(), hashlib.sha256).hexdigest()
    return f"{PREFIX}{b}.{sig}"

def parse_token(store: Store, token: str) -> dict:
    try:
        assert token.startswith(PREFIX)
        b, sig = token[len(PREFIX):].rsplit(".", 1)
        good = hmac.new(_secret(store), b.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good): raise ValueError
        return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    except Exception:
        raise Denied("TOKEN_INVALID", "signature or format")

def revoke_grant(store: Store, grant_id: str, reason: str, security: bool = False):
    """Revoke a grant and every token delegated under it. security=True blocks automatic restoration."""
    g = store.update("grant", grant_id, status="REVOKED", revoked_reason=reason, security_revoked=security,
                     revoked_at=store.now().isoformat())
    for ident in store.list("identity", grant=grant_id):
        store.update("identity", ident["id"], status="REVOKED")
    for t in store.list("token"):
        if store.data("identity", t["identity"]).get("grant") == grant_id and t["status"] == "ACTIVE":
            store.update("token", t["id"], status="REVOKED")
    return g


def _check_identity(store, identity_id, jti, tool, deployment, layer):
    caller, target = identity_id, deployment or "-"
    t = store.get("token", jti) if jti else None
    if jti and (not t or t["data"]["status"] != "ACTIVE"): raise Denied("TOKEN_REVOKED")
    ident = store.get("identity", identity_id)
    if not ident or ident["data"]["status"] != "ACTIVE": raise Denied("IDENTITY_REVOKED")
    ident = ident["data"]
    grant = store.data("grant", ident["grant"])
    if grant["status"] != "ACTIVE": raise Denied("GRANT_REVOKED")
    if tool and tool not in grant["tools"]: raise Denied("TOOL_NOT_IN_GRANT", tool)
    agent_id = ident.get("agent_id")
    if agent_id:
        ag = store.data("agent", agent_id)
        if ag.get("suspended"): raise Denied("AGENT_SUSPENDED", agent_id)
        if ag["lifecycle_state"] not in ADMITTING_AGENT_STATES: raise Denied("AGENT_NOT_ADMITTING", ag["lifecycle_state"])
        if ag.get("admission") != "OPEN": raise Denied("ADMISSION_CLOSED", agent_id)
        if deployment:
            d = store.data("deployment", deployment)
            if d["agent_id"] != agent_id: raise Denied("DEPLOYMENT_SCOPE_MISMATCH", deployment)
            if d.get("admission") != "OPEN" or d["desired_state"] != "RUNNING": raise Denied("DEPLOYMENT_NOT_ADMITTING", deployment)
    store.observe(caller, target, tool or "-", f"ALLOW@{layer}")
    return {"identity": caller, "agent_id": agent_id, "grant": ident["grant"], "tools": grant["tools"]}


def authorize_identity(store: Store, identity_id: str, *, tool=None, deployment=None, layer="?") -> dict:
    """Token-less re-check (queued/scheduled work): identity+grant+lifecycle must still be valid at execution time."""
    try:
        return _check_identity(store, identity_id, None, tool, deployment, layer)
    except Denied as e:
        store.observe(identity_id, deployment or "-", tool or "-", f"DENY:{e.code}@{layer}")
        raise


def authorize(store: Store, token: str, *, tool: str | None = None, deployment: str | None = None, layer: str = "?") -> dict:
    """Return principal dict or raise Denied. Records an observation either way."""
    caller, target = "UNKNOWN", deployment or "-"
    try:
        p = parse_token(store, token or "")
        caller = p["sub"]
        if p["exp"] < store.now().timestamp(): raise Denied("TOKEN_EXPIRED")
        t = store.get("token", p["jti"])
        if not t or t["data"]["status"] != "ACTIVE": raise Denied("TOKEN_REVOKED")
        return _check_identity(store, caller, p["jti"], tool, deployment, layer)
    except Denied as e:
        store.observe(caller, target, tool or "-", f"DENY:{e.code}@{layer}")
        raise


def admit_agent_invocation(store: Store, agent_id: str, deployment: str, layer: str, caller: str = "?"):
    """Lifecycle admission for an agent target; denials are recorded as observations (used for brownout detection)."""
    try:
        _admit(store, agent_id, deployment)
    except Denied as e:
        store.observe(caller, deployment, f"invoke:{agent_id}", f"DENY:{e.code}@{layer}")
        raise


def _admit(store, agent_id, deployment):
    ag = store.data("agent", agent_id)
    if ag.get("suspended"): raise Denied("AGENT_SUSPENDED", agent_id)
    if ag["lifecycle_state"] not in ADMITTING_AGENT_STATES: raise Denied("AGENT_NOT_ADMITTING", ag["lifecycle_state"])
    if ag.get("admission") != "OPEN": raise Denied("ADMISSION_CLOSED", agent_id)
    d = store.data("deployment", deployment)
    if d["agent_id"] != agent_id or d.get("admission") != "OPEN" or d["desired_state"] != "RUNNING":
        raise Denied("DEPLOYMENT_NOT_ADMITTING", deployment)


def replay_token(store: Store, jti: str) -> str:
    """Re-create the signed bearer string of a previously issued token (verification probes: a cached/leaked
    credential presented after revocation). Revocation state, not signature, must cause the denial."""
    payload = store.data("token", jti)["payload"]
    b = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    return f"{PREFIX}{b}.{hmac.new(_secret(store), b.encode(), hashlib.sha256).hexdigest()}"

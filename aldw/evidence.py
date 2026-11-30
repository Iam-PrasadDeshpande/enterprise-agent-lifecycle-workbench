"""Evidence export with SHA-256 manifest. Tamper-EVIDENCE only: a digest does not prove who acted
(non-repudiation) and an SQLite file is editable. The chain head should be recorded out-of-band to detect
wholesale replacement. An optional HMAC with the local key detects modification by anyone WITHOUT the key."""
from __future__ import annotations
import hashlib, hmac, json
from pathlib import Path
from .store import Store, canon, SECRET_VAL_PAT
from .enforce import _secret

EXPORT_STATE_KINDS = ["capability", "agent", "agent_version", "deployment", "component", "dependency", "approval", "retirement",
                      "obligation", "consumer", "closure_evidence", "archive", "candidate", "registry"]


def export(store: Store, outdir: str) -> dict:
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    evs = store.events()
    with open(out / "events.jsonl", "w", encoding="utf8") as f:
        for e in evs:
            body = {k: v for k, v in e.items() if k not in ("seq", "prev_hash", "hash")}
            f.write(json.dumps({"seq": e["seq"], "body": body, "prev_hash": e["prev_hash"], "hash": e["hash"]}, sort_keys=True) + "\n")
    state = {k: store.list(k) for k in EXPORT_STATE_KINDS}
    for rows in state.values():
        for r in rows:
            r.pop("probe_jti", None)
    (out / "state_snapshot.json").write_text(json.dumps(state, indent=1, sort_keys=True, default=str), encoding="utf8")
    files = {}
    for n in ("events.jsonl", "state_snapshot.json"):
        files[n] = hashlib.sha256((out / n).read_bytes()).hexdigest()
    head = evs[-1]["hash"] if evs else "GENESIS"
    man = {"format": "ALDW-EVIDENCE-MANIFEST/1", "event_count": len(evs), "chain_head": head, "files": files,
           "sim_time": store.now().isoformat(), "classification_note": "SYNTHETIC/LOCAL SANDBOX evidence; digest != non-repudiation; no live external verification",
           "hmac_sha256": hmac.new(_secret(store), (head + canon(files)).encode(), hashlib.sha256).hexdigest()}
    (out / "MANIFEST.json").write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf8")
    blob = "".join((out / n).read_text(encoding="utf8") for n in files)
    assert not SECRET_VAL_PAT.search(blob), "secret-like value in export"
    return man


def verify_chain(store: Store) -> dict:
    prev, bad = "GENESIS", []
    for e in store.events():
        body = {k: v for k, v in e.items() if k not in ("seq", "prev_hash", "hash")}
        h = hashlib.sha256((prev + canon(body)).encode()).hexdigest()
        if e["prev_hash"] != prev or e["hash"] != h:
            bad.append(e["seq"])
        prev = e["hash"]
    return {"ok": not bad, "broken_at": bad[:5], "head": prev}

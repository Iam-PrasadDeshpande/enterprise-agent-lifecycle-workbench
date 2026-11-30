"""Standalone evidence verifier (stdlib only; does not import aldw).
Usage: python scripts/verify_evidence.py <export_dir> [--expect-head <sha256>]
Checks: file digests vs MANIFEST, hash-chain continuity, manifest chain head. It proves INTEGRITY relative to the
manifest only; a party who can rewrite both files and manifest defeats it unless the head is held out-of-band."""
import hashlib, json, sys
from pathlib import Path


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), default=str)


def verify(d, expect_head=None):
    d = Path(d)
    man = json.loads((d / "MANIFEST.json").read_text(encoding="utf8"))
    problems = []
    for n, h in man["files"].items():
        if hashlib.sha256((d / n).read_bytes()).hexdigest() != h:
            problems.append(f"DIGEST_MISMATCH:{n}")
    prev, count = "GENESIS", 0
    for line in (d / "events.jsonl").read_text(encoding="utf8").splitlines():
        e = json.loads(line)
        count += 1
        if e["prev_hash"] != prev or hashlib.sha256((prev + canon(e["body"])).encode()).hexdigest() != e["hash"]:
            problems.append(f"CHAIN_BROKEN_AT_SEQ:{e['seq']}")
            break
        prev = e["hash"]
    if count != man["event_count"]:
        problems.append("EVENT_COUNT_MISMATCH")
    if prev != man["chain_head"] and not any(p.startswith("CHAIN") for p in problems):
        problems.append("HEAD_MISMATCH")
    if expect_head and expect_head != prev:
        problems.append("HEAD_DIFFERS_FROM_OUT_OF_BAND_VALUE")
    return {"ok": not problems, "problems": problems, "events": count, "head": prev}


if __name__ == "__main__":
    args = sys.argv[1:]
    eh = args[args.index("--expect-head") + 1] if "--expect-head" in args else None
    r = verify(args[0], eh)
    print(json.dumps(r, indent=1))
    sys.exit(0 if r["ok"] else 1)

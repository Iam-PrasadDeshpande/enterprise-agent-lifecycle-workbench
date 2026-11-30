"""AC44: documented capabilities/claims must map to existing, executed tests; closed findings need evidence."""
import ast, csv
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parent.parent


def all_tests():
    out = set()
    for f in (ROOT / "tests").glob("test_*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf8"))):
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                out.add(f"tests/{f.name}::{n.name}")
    return out


@pytest.mark.ac("AC44")
def test_every_claim_maps_to_existing_tests_and_closed_findings_have_evidence():
    tests = all_tests()
    rows = list(csv.DictReader(open(ROOT / "docs/research/CLAIM_TRACEABILITY.csv", encoding="utf8")))
    assert len(rows) >= 15
    for r in rows:
        refs = [t for t in r["tests"].split(";") if t.startswith("tests/")]
        assert refs or r["tests"].startswith("(limitation"), r["claim_id"]
        for t in refs:
            assert t in tests, f"{r['claim_id']} references missing test {t}"
    for r in csv.DictReader(open(ROOT / "docs/governance/FINDINGS_REGISTER.csv", encoding="utf8")):
        if r["status"].startswith("CLOSED"):
            assert r["implementation or test evidence"] not in ("", "none"), r["finding_id"]
        if r["finding_id"] >= "F25" and r["finding_id"].startswith("F"):
            assert r["status"] != "CLOSED_LOCAL"     # F25-F38 text unavailable: must never be marked closed

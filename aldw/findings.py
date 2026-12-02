"""Findings register loader. A finding either has its text (source_state ESTABLISHED) or carries an explicit SOURCE_MISSING marker plus the
path where the source is expected. Text is never invented: placeholder rows are rendered as an explicit 'source missing' state."""
from __future__ import annotations
import csv
from pathlib import Path

PLACEHOLDER = "(text unavailable)"


def load(path) -> list[dict]:
    rows = []
    for r in csv.DictReader(open(path, encoding="utf8")):
        missing = r["title"].strip() == PLACEHOLDER or r.get("source_state") == "SOURCE_MISSING"
        rows.append({**r, "state": "SOURCE_MISSING" if missing else "ESTABLISHED"})
    return rows


def problems(rows: list[dict]) -> list[str]:
    """A finding must have text OR an explicit SOURCE_MISSING marker (with an expected source path). Anything else is a defect."""
    out = []
    for r in rows:
        txt = r["title"].strip()
        if not txt: out.append(f"{r['finding_id']}: empty title")
        elif txt == PLACEHOLDER:
            if r.get("source_state") != "SOURCE_MISSING": out.append(f"{r['finding_id']}: placeholder text without an explicit SOURCE_MISSING marker")
            if not r.get("expected_source_path"): out.append(f"{r['finding_id']}: SOURCE_MISSING without expected_source_path")
            if "SOURCE_MISSING" not in r["resolution / design decision"]: out.append(f"{r['finding_id']}: resolution does not state SOURCE_MISSING")
    return out

"""Fetch the research baseline sources (public pages only), recording status/title/hash/retrieval time and keyword evidence.
Usage: python scripts/research_fetch.py  -> docs/research/FETCH_LOG.csv and artifacts/research/<id>.txt (text extracts, not committed)."""
import csv, hashlib, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parent.parent
SRC = {
 "R01": "https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentops03.html",
 "R02": "https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentops03-bp01.html",
 "R03": "https://airc.nist.gov/airmf-resources/airmf/5-sec-core/",
 "R04": "https://airc.nist.gov/airmf-resources/playbook/govern/",
 "R05": "https://learn.microsoft.com/en-us/microsoft-365/admin/manage/agent-actions?view=o365-worldwide",
 "R06": "https://docs.cloud.google.com/agent-registry/manage-agents",
 "R07": "https://docs.cloud.google.com/gemini-enterprise-agent-platform/agents",
 "R08": "https://help.sap.com/docs/Joule_Studio/45f9d2b8914b4f0ba731570ff9a85313/fd668d4882674747adeec37ea721d04c.html",
 "R09": "https://developers.openai.com/cookbook/examples/agents_sdk/agent_improvement_loop",
 "R10": "https://docs.aws.amazon.com/prescriptive-guidance/latest/agentic-ai-serverless/prompt-agent-and-model.html",
 "R11": "https://www.canada.ca/en/government/system/digital-government/online-security-privacy/cyber-security-guidance-policy/government-canada-artificial-intelligence-security-risk-management-framework.html",
 "R12": "https://www.iso.org/standard/81118.html",
 "R13": "https://www.iso.org/standard/42001",
 "R14": "https://www.anthropic.com/research/building-effective-agents",
 "R15": "https://genai.owasp.org/top-10-for-agentic-applications-2026/",
 "R16": "https://genai.owasp.org/agentic-applications-2026/asi03-identity-and-privilege-abuse/",
 "R17": "https://docs.aws.amazon.com/bedrock-agentcore-control/latest/APIReference/API_DeleteAgentRuntime.html",
 "A01": "https://modelcontextprotocol.io/specification/latest/basic/lifecycle",
 "A02": "https://modelcontextprotocol.io/specification/latest/basic/authorization",
 "A03": "https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/",
 "A04": "https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-dependencies",
}
KW = ["decommission", "retire", "retirement", "deprecat", "delete", "undeploy", "shared", "dependen", "revok", "lifecycle", "registry", "version", "owner", "rollback", "business continuity", "archive", "retention", "identity"]

def get(item):
    k, u = item
    t0 = datetime.now(timezone.utc).isoformat()
    try:
        r = httpx.get(u, follow_redirects=True, timeout=40, headers={"User-Agent": "Mozilla/5.0 (research-register; local)"})
        html = r.text
        title = (re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I) or [None, ""])[1].strip()[:140]
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style).*?</\1>", " ", html)))
        (ROOT / "artifacts" / "research").mkdir(parents=True, exist_ok=True)
        (ROOT / "artifacts" / "research" / f"{k}.txt").write_text(txt, encoding="utf8")
        hits = {w: len(re.findall(w, txt, re.I)) for w in KW}
        lm = r.headers.get("last-modified", "")
        return dict(id=k, url=u, http_status=r.status_code, final_url=str(r.url), title=title, bytes=len(r.content), sha256=hashlib.sha256(r.content).hexdigest()[:16],
                    retrieved_utc=t0, last_modified_header=lm, text_chars=len(txt), keyword_hits=";".join(f"{a}={b}" for a, b in hits.items() if b))
    except Exception as e:
        return dict(id=k, url=u, http_status="ERR", final_url="", title="", bytes=0, sha256="", retrieved_utc=t0, last_modified_header="", text_chars=0, keyword_hits=f"ERROR:{type(e).__name__}")

with ThreadPoolExecutor(8) as ex:
    rows = list(ex.map(get, SRC.items()))
out = ROOT / "docs" / "research" / "FETCH_LOG.csv"
with open(out, "w", newline="", encoding="utf8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows: print(r["id"], r["http_status"], r["text_chars"], r["title"][:60])

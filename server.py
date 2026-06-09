#!/usr/bin/env python3
from __future__ import annotations

import csv
import io
import json
import mimetypes
import os
import re
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

try:
    from pypdf import PdfReader
except Exception:  # pragma: no cover
    PdfReader = None

try:
    import docx
except Exception:  # pragma: no cover
    docx = None

try:
    import openpyxl
except Exception:  # pragma: no cover
    openpyxl = None


ROOT = Path(__file__).resolve().parent
UPLOAD_ROOT = ROOT / ".uploads"
MAX_UPLOAD_BYTES = 40 * 1024 * 1024
SEC_USER_AGENT = os.environ.get(
    "SEC_USER_AGENT",
    "InvestmentCommitteeAgent/1.0 contact@example.com",
)


@dataclass
class UploadedDocument:
    id: str
    name: str
    kind: str
    bytes: int
    text: str
    preview: str


@dataclass
class ResearchItem:
    title: str
    url: str
    source: str
    snippet: str


def slugify(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return value[:80] or "company"


def response_json(handler: BaseHTTPRequestHandler, payload: dict[str, Any], status: int = 200) -> None:
    data = json.dumps(payload, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def response_file(handler: BaseHTTPRequestHandler, path: Path) -> None:
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    data = path.read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def parse_multipart(body: bytes, content_type: str) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]:
    match = re.search(r"boundary=(?P<boundary>[^;]+)", content_type)
    if not match:
        raise ValueError("Missing multipart boundary")
    boundary = ("--" + match.group("boundary").strip('"')).encode()
    fields: dict[str, str] = {}
    files: list[tuple[str, str, bytes]] = []
    for part in body.split(boundary):
        part = part.strip(b"\r\n")
        if not part or part == b"--":
            continue
        header_blob, _, content = part.partition(b"\r\n\r\n")
        headers = header_blob.decode("utf-8", "replace")
        name_match = re.search(r'name="([^"]+)"', headers)
        filename_match = re.search(r'filename="([^"]*)"', headers)
        if not name_match:
            continue
        name = name_match.group(1)
        if filename_match and filename_match.group(1):
            files.append((name, Path(filename_match.group(1)).name, content.rstrip(b"\r\n")))
        else:
            fields[name] = content.decode("utf-8", "replace").strip()
    return fields, files


def extract_text(filename: str, raw: bytes) -> tuple[str, str]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        if PdfReader is None:
            return "pdf", "PDF extraction package unavailable."
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        try:
            reader = PdfReader(tmp_path)
            pages = [(page.extract_text() or "") for page in reader.pages[:120]]
            return "pdf", "\n\n".join(pages)
        finally:
            Path(tmp_path).unlink(missing_ok=True)
    if suffix == ".docx":
        if docx is None:
            return "docx", "DOCX extraction package unavailable."
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        try:
            document = docx.Document(tmp_path)
            return "docx", "\n".join(p.text for p in document.paragraphs)
        finally:
            Path(tmp_path).unlink(missing_ok=True)
    if suffix in {".xlsx", ".xlsm"}:
        if openpyxl is None:
            return "spreadsheet", "Spreadsheet extraction package unavailable."
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        try:
            wb = openpyxl.load_workbook(tmp_path, read_only=True, data_only=True)
            rows: list[str] = []
            for ws in wb.worksheets[:5]:
                rows.append(f"Sheet: {ws.title}")
                for row in ws.iter_rows(max_row=80, values_only=True):
                    values = [str(cell) for cell in row if cell is not None]
                    if values:
                        rows.append(" | ".join(values))
            return "spreadsheet", "\n".join(rows)
        finally:
            Path(tmp_path).unlink(missing_ok=True)
    if suffix == ".csv":
        decoded = raw.decode("utf-8", "replace")
        rows = csv.reader(io.StringIO(decoded))
        return "csv", "\n".join(" | ".join(row) for _, row in zip(range(120), rows))
    return "text", raw.decode("utf-8", "replace")


def summarize_text(text: str, limit: int = 600) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact[:limit] + ("..." if len(compact) > limit else "")


def keyword_hits(text: str, terms: list[str]) -> list[str]:
    lower = text.lower()
    return [term for term in terms if term.lower() in lower]


def sentences_with_terms(text: str, terms: list[str], max_items: int = 8) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text))
    hits = []
    for sentence in sentences:
        if len(sentence) < 45:
            continue
        lowered = sentence.lower()
        if any(term.lower() in lowered for term in terms):
            hits.append(sentence[:280])
        if len(hits) >= max_items:
            break
    return hits


def http_get(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": SEC_USER_AGENT,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def duckduckgo_search(query: str, max_results: int = 5) -> list[ResearchItem]:
    url = "https://duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    try:
        html = http_get(url)
    except Exception:
        return []
    items: list[ResearchItem] = []
    blocks = re.findall(r'<a rel="nofollow" class="result__a" href="(.*?)".*?>(.*?)</a>.*?<a class="result__snippet".*?>(.*?)</a>', html, re.S)
    for href, title, snippet in blocks[:max_results]:
        cleaned_title = re.sub(r"<.*?>", "", title)
        cleaned_snippet = re.sub(r"<.*?>", "", snippet)
        parsed = urllib.parse.urlparse(href)
        qs = urllib.parse.parse_qs(parsed.query)
        actual_url = qs.get("uddg", [href])[0]
        items.append(
            ResearchItem(
                title=urllib.parse.unquote(cleaned_title),
                url=urllib.parse.unquote(actual_url),
                source="web",
                snippet=urllib.parse.unquote(cleaned_snippet),
            )
        )
    return items


def sec_lookup(company: str) -> dict[str, Any] | None:
    try:
        data = json.loads(http_get("https://www.sec.gov/files/company_tickers.json"))
    except Exception:
        return None
    normalized = re.sub(r"[^a-z0-9]", "", company.lower())
    best = None
    for row in data.values():
        title = row.get("title", "")
        ticker = row.get("ticker", "")
        score = 0
        if normalized and normalized in re.sub(r"[^a-z0-9]", "", title.lower()):
            score += 3
        if company.lower() == ticker.lower():
            score += 5
        if company.lower() in title.lower():
            score += 2
        if score and (best is None or score > best[0]):
            best = (score, row)
    if not best:
        return None
    row = best[1]
    cik = str(row["cik_str"]).zfill(10)
    filings: list[dict[str, str]] = []
    try:
        submissions = json.loads(http_get(f"https://data.sec.gov/submissions/CIK{cik}.json"))
        recent = submissions.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        accession = recent.get("accessionNumber", [])
        primary = recent.get("primaryDocument", [])
        for form, date, acc, doc in zip(forms, dates, accession, primary):
            if form in {"10-K", "10-Q", "8-K", "S-1"}:
                acc_clean = acc.replace("-", "")
                filings.append(
                    {
                        "form": form,
                        "date": date,
                        "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc_clean}/{doc}",
                    }
                )
            if len(filings) >= 6:
                break
    except Exception:
        filings = []
    return {"ticker": row.get("ticker"), "cik": cik, "name": row.get("title"), "filings": filings}


def source_pack(company: str, company_type: str) -> list[ResearchItem]:
    queries = [
        f"{company} company overview revenue business model",
        f"{company} competitors market share industry analysis",
        f"{company} risks litigation customer concentration debt",
        f"{company} recent news acquisition earnings",
    ]
    results: list[ResearchItem] = []
    for query in queries:
        results.extend(duckduckgo_search(query, 3))
    if company_type == "public":
        sec = sec_lookup(company)
        if sec:
            for filing in sec["filings"]:
                results.insert(
                    0,
                    ResearchItem(
                        title=f"{sec['ticker']} {filing['form']} filed {filing['date']}",
                        url=filing["url"],
                        source="SEC EDGAR",
                        snippet=f"SEC filing for {sec['name']} ({sec['ticker']}), CIK {sec['cik']}.",
                    ),
                )
    seen: set[str] = set()
    deduped: list[ResearchItem] = []
    for item in results:
        key = item.url.lower()
        if key not in seen:
            deduped.append(item)
            seen.add(key)
    return deduped[:16]


def build_agents(company: str, company_type: str, documents: list[UploadedDocument], research: list[ResearchItem]) -> list[dict[str, Any]]:
    full_text = "\n\n".join(doc.text for doc in documents)
    all_sources = "\n".join(f"{item.title} {item.snippet}" for item in research)
    combined = f"{full_text}\n\n{all_sources}"
    sector_terms = [
        "software", "healthcare", "industrial", "consumer", "financial", "energy",
        "market", "platform", "subscription", "manufacturing", "services", "retail",
    ]
    risk_terms = [
        "risk", "competition", "debt", "leverage", "litigation", "decline", "margin",
        "customer concentration", "regulatory", "cybersecurity", "supply chain",
    ]
    thesis_terms = [
        "growth", "margin", "recurring", "retention", "cash flow", "expansion",
        "synergy", "pipeline", "market leader", "moat",
    ]
    doc_names = ", ".join(doc.name for doc in documents) or "No uploaded documents"
    research_count = len(research)
    company_profile = sentences_with_terms(combined, ["revenue", "business", "customer", "product", "segment", "founded"], 7)
    industry_evidence = sentences_with_terms(combined, sector_terms + ["competitor", "market share"], 7)
    risk_evidence = sentences_with_terms(combined, risk_terms, 8)
    thesis_evidence = sentences_with_terms(combined, thesis_terms, 8)
    challenges = sentences_with_terms(combined, ["however", "could", "may", "uncertain", "pressure", "challenge"], 6)
    if not company_profile:
        company_profile = [
            f"{company} is being evaluated as a {'public' if company_type == 'public' else 'private'} company using uploaded materials and web research.",
            f"Uploaded source set: {doc_names}. Web research sources found: {research_count}.",
        ]
    if not industry_evidence:
        industry_evidence = [
            "Industry work should triangulate market size, growth, customer buying criteria, and concentration among leading competitors.",
            "Competitor set should include direct substitutes, adjacent platform vendors, and internally built alternatives where applicable.",
        ]
    if not risk_evidence:
        risk_evidence = [
            "Primary diligence risks include market growth durability, competitive pressure, margin sustainability, customer concentration, regulatory exposure, and quality of earnings.",
        ]
    if not thesis_evidence:
        thesis_evidence = [
            "The base investment thesis should be proven with evidence for growth durability, margin expansion, defensibility, management quality, and exit optionality.",
        ]
    if not challenges:
        challenges = [
            "The bear case should pressure-test whether the company can sustain growth without increasing acquisition cost, discounting, or capital intensity.",
            "The committee should require disconfirming evidence, not only management-provided proof points.",
        ]
    return [
        {
            "id": 1,
            "name": "Company Extraction Agent",
            "objective": "Extract company information from uploads and public sources.",
            "findings": company_profile,
            "confidence": "Medium" if documents or research else "Low",
        },
        {
            "id": 2,
            "name": "Industry and Competitor Agent",
            "objective": "Build market structure, competitor, and positioning analysis.",
            "findings": industry_evidence,
            "confidence": "Medium" if research else "Low",
        },
        {
            "id": 3,
            "name": "Risk Agent",
            "objective": "Identify material underwriting, execution, and exit risks.",
            "findings": risk_evidence,
            "confidence": "Medium" if risk_evidence else "Low",
        },
        {
            "id": 4,
            "name": "Investment Thesis Agent",
            "objective": "Create the affirmative investment case.",
            "findings": thesis_evidence,
            "confidence": "Medium",
        },
        {
            "id": 5,
            "name": "Challenge Agent",
            "objective": "Attack assumptions and define confirmatory diligence.",
            "findings": challenges,
            "confidence": "Medium",
        },
        {
            "id": 6,
            "name": "IC Memo Agent",
            "objective": "Synthesize evidence into a committee-ready package.",
            "findings": [
                "Prepared a structured memo with recommendation, thesis, risks, diligence agenda, and source appendix.",
                "Memo can be exported as Markdown from the interface and revised as more source documents are added.",
            ],
            "confidence": "Medium",
        },
    ]


def memo_markdown(company: str, company_type: str, docs: list[UploadedDocument], research: list[ResearchItem], agents: list[dict[str, Any]]) -> str:
    agent_by_id = {agent["id"]: agent for agent in agents}
    sources = "\n".join(f"- [{item.title}]({item.url}) - {item.source}. {item.snippet}" for item in research) or "- No web sources available in this run."
    uploaded = "\n".join(f"- {doc.name} ({doc.kind}, {doc.bytes:,} bytes): {doc.preview}" for doc in docs) or "- No uploaded documents."
    risks = "\n".join(f"- {item}" for item in agent_by_id[3]["findings"])
    thesis = "\n".join(f"- {item}" for item in agent_by_id[4]["findings"])
    challenges = "\n".join(f"- {item}" for item in agent_by_id[5]["findings"])
    industry = "\n".join(f"- {item}" for item in agent_by_id[2]["findings"])
    profile = "\n".join(f"- {item}" for item in agent_by_id[1]["findings"])
    return f"""# Investment Committee Memo: {company}

**Company type:** {company_type.title()}
**Generated:** {time.strftime("%Y-%m-%d %H:%M:%S")}
**Preliminary recommendation:** Proceed to focused diligence, subject to validation of market durability, financial quality, and risk mitigants.

## Executive Summary

{company} has been reviewed through a six-agent workflow combining uploaded source documents and online research. The current output is an initial IC package designed to frame the underwriting question, identify the strongest investable angles, and surface the diligence items that could break the case.

## Company Overview

{profile}

## Industry and Competitive Position

{industry}

## Investment Thesis

{thesis}

## Key Risks

{risks}

## Challenge Agent Review

{challenges}

## Diligence Agenda

- Validate revenue mix, recurring revenue quality, retention, churn, pricing power, and backlog where applicable.
- Benchmark gross margin, EBITDA margin, sales efficiency, capital intensity, and working capital needs versus competitors.
- Conduct customer calls focused on switching costs, ROI, implementation pain, alternatives, and renewal intent.
- Confirm management forecast credibility against historical variance, market growth, and operating leverage assumptions.
- Review legal, regulatory, cybersecurity, data privacy, supply chain, and customer concentration exposures.
- Build downside case and exit case with sensitivity to multiple compression and slower growth.

## Uploaded Documents

{uploaded}

## Source Appendix

{sources}
""".strip()


def run_workflow(
    company: str,
    company_type: str,
    files: list[tuple[str, bytes]] | None = None,
    use_online: bool = True,
) -> dict[str, Any]:
    company = company.strip()
    company_type = company_type.strip().lower()
    if company_type not in {"public", "private"}:
        company_type = "private"
    if not company:
        raise ValueError("Company name is required.")

    documents: list[UploadedDocument] = []
    for filename, raw in files or []:
        if not raw:
            continue
        safe_name = Path(filename).name
        kind, text = extract_text(safe_name, raw)
        documents.append(
            UploadedDocument(
                id=slugify(safe_name) + f"-{len(documents) + 1}",
                name=safe_name,
                kind=kind,
                bytes=len(raw),
                text=text[:180_000],
                preview=summarize_text(text, 500),
            )
        )

    research = source_pack(company, company_type) if use_online else []
    agents = build_agents(company, company_type, documents, research)
    memo = memo_markdown(company, company_type, documents, research, agents)
    return {
        "company": company,
        "companyType": company_type,
        "documents": documents,
        "research": research,
        "agents": agents,
        "memo": memo,
        "networkStatus": "online sources collected"
        if research
        else "no online sources returned; memo used uploaded documents and generic diligence framework",
    }


class AppHandler(BaseHTTPRequestHandler):
    server_version = "InvestmentCommitteeAgent/1.0"

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            response_file(self, ROOT / "index.html")
            return
        target = (ROOT / path.lstrip("/")).resolve()
        if ROOT in target.parents and target.exists() and target.is_file():
            response_file(self, target)
            return
        response_json(self, {"error": "Not found"}, 404)

    def do_POST(self) -> None:
        if self.path != "/api/run":
            response_json(self, {"error": "Not found"}, 404)
            return
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length > MAX_UPLOAD_BYTES:
            response_json(self, {"error": "Uploads exceed 40MB limit for this local app."}, 413)
            return
        body = self.rfile.read(content_length)
        try:
            fields, files = parse_multipart(body, self.headers.get("Content-Type", ""))
            company = fields.get("company", "")
            company_type = fields.get("companyType", "private")
            use_online = fields.get("onlineResearch", "true") == "true"
            run_dir = UPLOAD_ROOT / f"{slugify(company)}-{int(time.time())}"
            run_dir.mkdir(parents=True, exist_ok=True)
            workflow_files: list[tuple[str, bytes]] = []
            for _, filename, raw in files:
                if not raw:
                    continue
                safe_name = Path(filename).name
                (run_dir / safe_name).write_bytes(raw)
                workflow_files.append((safe_name, raw))
            result = run_workflow(company, company_type, workflow_files, use_online)
            response_json(
                self,
                {
                    "company": result["company"],
                    "companyType": result["companyType"],
                    "documents": [asdict(doc) | {"text": ""} for doc in result["documents"]],
                    "research": [asdict(item) for item in result["research"]],
                    "agents": result["agents"],
                    "memo": result["memo"],
                    "networkStatus": result["networkStatus"],
                },
            )
        except Exception as exc:
            response_json(self, {"error": str(exc)}, 500)

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"{self.address_string()} - {fmt % args}")


def main() -> None:
    shutil.rmtree(UPLOAD_ROOT, ignore_errors=True)
    UPLOAD_ROOT.mkdir(exist_ok=True)
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), AppHandler)
    print(f"Investment Committee Agent running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()

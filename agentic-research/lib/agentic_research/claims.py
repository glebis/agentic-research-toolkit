"""ar claims: extract checkable claims from a report into an unverified ledger skeleton.

Extraction only (numbers, quotes, dated events, URLs). Nothing is checked here:
every claim starts `unverified` with no evidence, and URLs found in the report
are recorded as sources not yet read.
"""
import datetime
import json
import re
from pathlib import Path

from . import ledger
from .urls import check_url

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
NUMERIC = [
    r"(?:\d{1,3}(?:,\d{3})*|\d+)\s+(?:GitHub\s+)?stars?",
    r"(?:\d{1,3}(?:,\d{3})*|\d+)\s+(?:agent|user|member|developer|installation|instance)s?",
    r"[$€£]\d{1,3}(?:,\d{3})*(?:\.\d+)?\s*(?:million|billion|M|B)\b",
    r"\d{1,3}(?:,\d{3})*(?:\.\d+)?\s*(?:million|billion)\s+(?:valuation|funding|investment)",
    r"\d+(?:\.\d+)?\s*%",
    rf"(?:{MONTHS})\s+\d{{1,2}},?\s+\d{{4}}",
    r"\d{1,3}(?:,\d{3})*\s+commits?",
    r"\d+\s+(?:year|month|week|day|hour)s?",
    # General counts and measures: "27 references", "24 distinct URLs", "1,000 credits".
    r"(?<![#\w/.-])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\w)",
    r"(?<![#\w/.-])\d+(?:\.\d+)?\s+(?:[A-Za-z][A-Za-z-]+\s+)?[A-Za-z][A-Za-z-]{2,}",
    rf"(?:{MONTHS})\s+\d{{1,2}}(?!\d)",
]
QUOTES = [
    (r'"([^"]{10,}?)"\s*[-—–]\s*([^,\n]{3,50})', "standard"),
    (r'([^,\n]{3,50})\s+(?:said|told|wrote|noted|explained|recalls?|admits?|describes?|argues?):\s*"([^"]{10,}?)"', "said"),
    (r'"([^"]{10,}?)," ([^,\n]{3,50})\s+(?:said|told|wrote)', "trailing"),
]
EVENTS = [
    r"\*\*([^*]+?)\*\*:\s*([^\n]+)",
    rf"((?:{MONTHS})\s+\d{{1,2}},?\s+\d{{4}})[.:]\s*([^\n]+)",
    r"By\s+([^,]+?),\s+([^\n]+)",
]
URL = re.compile(r"https?://[^\s)>\]]+|www\.[^\s)>\]]+")
MAX_LEN = 300


def sentence_at(text, start, end):
    """The line, then the sentence, around a match, trimmed for a readable claim."""
    ls = text.rfind("\n", 0, start) + 1
    le = text.find("\n", end)
    le = len(text) if le == -1 else le
    line = text[ls:le]
    s, e = start - ls, end - ls
    ss = max(line.rfind(". ", 0, s) + 2, 0) if line.rfind(". ", 0, s) != -1 else 0
    se = line.find(". ", e)
    sentence = line[ss:(se + 1 if se != -1 else len(line))]
    sentence = re.sub(r"\[([^\]]*)\]\(https?://[^)\s]+\)", r"\1", sentence)
    sentence = re.sub(r"\s+", " ", sentence.replace("**", "")).strip(" -*#>\t")
    return sentence[:MAX_LEN]


def mask_urls(text):
    """Blank out URLs (same length) so digits inside links never match as claims."""
    return URL.sub(lambda m: " " * len(m.group(0)), text)


def extract(text):
    """Return (statements, urls): ordered, de-duplicated claim texts and URLs."""
    found = []
    masked = mask_urls(text)
    for pattern in NUMERIC:
        for m in re.finditer(pattern, masked, re.I):
            found.append((m.start(), sentence_at(text, m.start(), m.end())))
    for pattern, kind in QUOTES:
        for m in re.finditer(pattern, text):
            quote, who = (m.group(2), m.group(1)) if kind == "said" else (m.group(1), m.group(2))
            found.append((m.start(), f'{who.strip()}: "{quote.strip()}"'[:MAX_LEN]))
    for pattern in EVENTS:
        for m in re.finditer(pattern, text, re.I):
            found.append((m.start(), f"{m.group(1).strip()}: {m.group(2).strip()}"[:MAX_LEN]))
    statements, seen = [], set()
    for _, s in sorted(found, key=lambda x: x[0]):
        key = re.sub(r"\W+", " ", s).lower().strip()
        if s and key not in seen:
            seen.add(key)
            statements.append(s)
    urls = []
    for m in URL.finditer(text):
        u = m.group(0).rstrip(".,;:!?'\"")
        if u.startswith("www."):
            u = "https://" + u
        if check_url(u) is None and u not in urls:
            urls.append(u)
    return statements, urls


def skeleton(text, question):
    statements, urls = extract(text)
    if not statements:
        raise ValueError("no checkable claims found in the report")
    today = datetime.date.today().isoformat()
    data = {
        "schema_version": 1,
        "question": question,
        "sources": [{"id": f"S-{i:03d}", "url": u, "checked_on": today, "status": "missing", "route": "imported"}
                    for i, u in enumerate(urls, 1)],
        "claims": [{"id": f"C-{i:03d}", "statement": s, "status": "unverified", "evidence": [],
                    "note": "Extracted from the report; not yet checked"}
                   for i, s in enumerate(statements, 1)],
        "decision_claim_ids": [],
    }
    ledger.validate(data)
    return data


def cmd_claims(a):
    data = skeleton(Path(a.report).read_text(encoding="utf-8"), a.question)
    Path(a.out).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(data['claims'])} claims, {len(data['sources'])} sources -> {a.out}")


def register(sub):
    c = sub.add_parser("claims", help="extract claims from a report into an unverified ledger skeleton")
    c.add_argument("report", type=Path)
    c.add_argument("out", type=Path)
    c.add_argument("--question", required=True)
    c.set_defaults(fn=cmd_claims)

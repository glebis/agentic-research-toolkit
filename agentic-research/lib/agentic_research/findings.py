"""Findings: an answer in sections, with charts, whose every number cites a ledger claim.

Use it when the question is answered with findings; use a shortlist when options are
eliminated on hard limits. Like a shortlist it holds no sources of its own.
"""
from dataclasses import dataclass
from pathlib import Path

from . import charts, ledger
from .shortlist import read_json

SCHEMA = "agentic-research/findings@1"


class FindingsError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise FindingsError(message)


@dataclass
class Section:
    heading: str
    paragraphs: list
    claim_ids: list
    charts: list


@dataclass
class Findings:
    data: dict
    ledger: dict
    sources: dict
    claims: dict
    sections: list
    warnings: list

    @property
    def claim_ids(self):
        """Every cited claim in reading order: the answer's premises, then each section."""
        out = list(self.ledger["decision_claim_ids"])
        for section in self.sections:
            out += section.claim_ids
            for chart in section.charts:
                out += chart.claim_ids
        return list(dict.fromkeys(out))

    @property
    def figures(self):
        """Every chart in reading order; the lead figure comes first."""
        return sorted((c for s in self.sections for c in s.charts), key=lambda c: c.id != self.data.get("lead"))


def load(path):
    path = Path(path)
    return build(read_json(path), base=path.parent)


def build(data, base=Path(".")):
    require(isinstance(data, dict) and data.get("schema") == SCHEMA, f"expected schema {SCHEMA}")
    for key in ("title", "question", "scope", "date", "answer"):
        require(ledger.string(data.get(key)), f"{key} is required")
    require(ledger.iso_date(data["date"]), "date must be an ISO date")
    raw = data.get("ledger")
    require(isinstance(raw, dict) or ledger.string(raw), "ledger must be a path or an embedded ledger")
    book = raw if isinstance(raw, dict) else read_json(Path(base) / raw)
    warnings = ledger.validate(book)
    sources, claims = ledger.index(book)
    rows = data.get("sections")
    require(isinstance(rows, list) and rows, "sections must be a nonempty list")
    sections, seen = [], set()
    for row in rows:
        require(isinstance(row, dict) and ledger.string(row.get("heading")), "every section needs a heading")
        name, body, cited = row["heading"], row.get("text", []), row.get("claims", [])
        body = [body] if isinstance(body, str) else body
        require(isinstance(body, list) and all(map(ledger.string, body)), f"{name}: text must be one or more paragraphs")
        require(isinstance(cited, list), f"{name}: claims must be a list")
        for cid in cited:
            require(isinstance(cid, str) and cid in claims, f"{name}: unknown claim {cid!r}")
        require(isinstance(row.get("charts", []), list), f"{name}: charts must be a list")
        drawn = [charts.load(chart, claims) for chart in row.get("charts", [])]
        for chart in drawn:
            require(chart.id not in seen, f"duplicate chart ID {chart.id}")
            seen.add(chart.id)
            warnings += chart.warnings
        require(body or drawn, f"{name}: section is empty")
        require(not body or cited or drawn, f"{name}: text without a cited claim or chart")
        sections.append(Section(name, body, cited, drawn))
    lead = data.get("lead")
    require(lead is None or (isinstance(lead, str) and lead in seen), "lead must be the ID of a chart in a section")
    for section in sections:
        require(section.paragraphs or [c.id for c in section.charts] != [lead], f"{section.heading}: the lead figure leaves this section empty")
    return Findings(data, book, sources, claims, sections, warnings)

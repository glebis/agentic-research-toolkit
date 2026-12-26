"""Shortlist: criteria and candidates whose every observation cites a ledger claim.

A shortlist holds no sources of its own. `ledger` is a path relative to the
shortlist file (or an embedded ledger object), and it is validated first.
"""
import json
import re
from decimal import Decimal
from dataclasses import dataclass, field
from pathlib import Path

from . import brief, gates, ledger, pagecheck

ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
SCHEMA = "agentic-research/shortlist@1"


@dataclass
class Standing:
    candidate: dict
    status: str
    failed: list
    unknown: list
    values: dict
    claim_ids: list = field(default_factory=list)


@dataclass
class Shortlist:
    data: dict
    ledger: dict
    criteria: dict
    sources: dict
    claims: dict
    standings: list
    warnings: list

    def source_ids(self, standing):
        """Source IDs cited by a candidate's claims, in first-use order."""
        out = []
        for cid in standing.claim_ids:
            for row in self.claims[cid]["evidence"]:
                if row["source_id"] not in out:
                    out.append(row["source_id"])
        return out


def ids(rows, label):
    out = {}
    if not isinstance(rows, list) or not rows:
        raise gates.GateError(f"{label} must be a nonempty list")
    for row in rows:
        key = row.get("id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not ID.fullmatch(key) or key in out:
            raise gates.GateError(f"{label}: invalid or duplicate ID {key!r}")
        out[key] = row
    return out


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load(path):
    path = Path(path)
    return build(read_json(path), base=path.parent)


def build(data, base=Path(".")):
    if data.get("schema") != SCHEMA:
        raise gates.GateError(f"expected schema {SCHEMA}")
    for key in ("title", "question", "scope", "date", "decision"):
        if not ledger.string(data.get(key)):
            raise gates.GateError(f"{key} is required")
    if not ledger.iso_date(data["date"]):
        raise gates.GateError("date must be an ISO date")
    raw = data.get("ledger")
    book = raw if isinstance(raw, dict) else read_json(Path(base) / raw)
    warnings = ledger.validate(book)
    sources, claims = ledger.index(book)
    criteria = ids(data.get("criteria"), "criteria")
    for rule in criteria.values():
        gates.check_criterion(rule)
    standings = []
    for cand in ids(data.get("candidates"), "candidates").values():
        status, failed, unknown, values = gates.evaluate(cand, criteria, claims)
        if "reported_status" in cand:
            reported = cand["reported_status"]
            if reported not in (gates.ELIGIBLE, gates.EXCLUDED, gates.PENDING):
                raise gates.GateError(f"{cand['id']}: invalid reported_status")
            if reported != status:
                details = [f"{k} = {show(values[k], criteria[k])}, requires {limit_text(criteria[k])}" for k in failed]
                details.extend(f"{k} unverified" for k in unknown)
                reason = " (" + ", ".join(details) + ")" if details else ""
                warnings.append(ledger.Wrong(f"{cand['id']}: reported {reported}, gate {status}{reason}"))
        cited = [o["claim"] for o in cand.get("observations", {}).values() if o.get("claim")]
        standings.append(Standing(cand, status, failed, unknown, values, list(dict.fromkeys(cited))))
        for key, obs in cand.get("observations", {}).items():
            if key not in unknown and not mentions(claims[obs["claim"]], values[key], criteria[key]):
                warnings.append(f"{cand['id']}/{key}: claim {obs['claim']} never states {fmt(values[key])}; check the transcription")
    if "brief" in data:
        warnings.extend(brief.validate(data["brief"], claims, standings))
    return Shortlist(data, book, criteria, sources, claims, standings, warnings)


WORDS = {0: r"\b(?:zero|free|no|none|not|never|without)\b|n[o'’]t\b", 1: r"\b(?:one|single|once)\b"}


def mentions(claim, value, rule):
    """Cheap transcription check: does the claim's text or evidence state this number, and not just its digits?"""
    if rule.get("unit") == "boolean" or isinstance(value, bool):
        return True
    text = " ".join([claim["statement"], *(f"{r.get('excerpt', '')} {r.get('value', '')}" for r in claim["evidence"])])
    joined = re.sub(r"(?<=\d)\s(?=\d{3}(?!\d))", "", text)  # 1 000 000
    if value in pagecheck.numbers(text) | pagecheck.numbers(joined):
        return True
    # "One region" or "no setup fee" states 1 or 0. When the statement is about another number, words
    # that appear only in the evidence do not count.
    if pagecheck.numbers(claim["statement"]):
        text = re.sub(r"\bfree (?:tier|plan|trial|version|account|credits?)\b", "", claim["statement"], flags=re.I)
    return value in WORDS and bool(re.search(WORDS[value], text, re.I))


def fmt(value):
    """Exact, readable numbers: 1000000 -> '1,000,000', 2.5 -> '2.5'. Never scientific."""
    if isinstance(value, bool) or value is None:
        return str(value)
    if float(value).is_integer():
        return f"{int(value):,}"
    whole, _, frac = format(Decimal(repr(value)), "f").partition(".")
    return f"{int(whole):,}" + (f".{frac}" if frac else "") if whole != "-0" else f"-0.{frac}"


def show(value, rule):
    if value is None:
        return "Unverified"
    if rule.get("unit") == "boolean":
        return "Yes" if value == 1 else "No"
    return f"{fmt(value)} {rule.get('unit', '')}".strip()


def limit_text(rule):
    unit = "" if rule.get("unit") == "boolean" else f" {rule.get('unit', '')}".rstrip()
    if rule.get("unit") == "boolean":
        return "required" if rule.get("min") == 1 else "must be absent"
    if "min" in rule and "max" in rule:
        return f"between {fmt(rule['min'])} and {fmt(rule['max'])}{unit}"
    return f"at least {fmt(rule['min'])}{unit}" if "min" in rule else f"at most {fmt(rule['max'])}{unit}"


def summary(sl):
    """JSON-ready gate result."""
    return {
        "title": sl.data["title"],
        "candidates": [
            {"id": s.candidate["id"], "name": s.candidate["name"], "status": s.status,
             "failed": s.failed, "unknown": s.unknown, "values": s.values, "claims": s.claim_ids}
            for s in sl.standings
        ],
        "warnings": sl.warnings,
    }

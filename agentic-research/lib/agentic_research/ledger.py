"""Evidence ledger, schema version 1: structure and references, not truth.

Optional fields added without a version bump (older ledgers stay valid):
  source.authority   owner | independent | aggregator | community | unknown
  source.origin      groups mirrors or extractions of one evidence origin
  claim.reviewed_by  agent:<id> | human:<id>
  claim.reviewed_at  when that review happened: ISO date, or datetime with a UTC offset
"""
import re
from datetime import date, datetime

from .urls import check_url

SOURCE_STATUS = ("read", "blocked", "missing")
ROUTES = ("browser", "api", "imported")
CLAIM_STATUS = ("supported", "inference", "conflicting", "unverified")
AUTHORITY = ("owner", "independent", "aggregator", "community", "unknown")
REVIEWER = re.compile(r"(agent|human):[A-Za-z0-9._@-]+")


class LedgerError(ValueError):
    pass


class Wrong(str):
    """A review line that is a clear error: strict checks and the finish hook act on it."""


class Reminder(str):
    """A review line that is expected in finished work, such as a missing human review."""


def require(condition, message):
    if not condition:
        raise LedgerError(message)


def string(value):
    return isinstance(value, str) and bool(value.strip())


def records(rows, label):
    require(isinstance(rows, list), f"{label} must be a list")
    by_id = {}
    for row in rows:
        require(isinstance(row, dict) and string(row.get("id")), f"{label}: ID required")
        key = row["id"]
        require(key not in by_id, f"{label}: duplicate ID {key}")
        by_id[key] = row
    return by_id


def iso_date(value):
    if not (isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def review_time(value):
    if iso_date(value):
        return True
    try:
        # Python 3.9 needs the offset spelled out.
        return "T" in value and datetime.fromisoformat(re.sub(r"Z$", "+00:00", value)).utcoffset() is not None
    except (TypeError, ValueError):
        return False


def check_review(row, label):
    if "reviewed_by" in row:
        require(isinstance(row["reviewed_by"], str) and REVIEWER.fullmatch(row["reviewed_by"]),
                f"{label}: reviewed_by must be agent:<id> or human:<id>")
    if "reviewed_at" in row:
        require("reviewed_by" in row, f"{label}: reviewed_at needs reviewed_by")
        require(review_time(row["reviewed_at"]), f"{label}: reviewed_at must be an ISO date or a datetime with a UTC offset")


def validate(data):
    """Raise LedgerError on a broken ledger; return a list of review warnings."""
    require(isinstance(data, dict) and type(data.get("schema_version")) is int
            and data["schema_version"] == 1, "unsupported schema version")
    require(string(data.get("question")), "question is required")
    sources = records(data.get("sources"), "sources")
    claims = records(data.get("claims"), "claims")
    require(bool(claims), "at least one claim is required")
    warnings = []
    for key, source in sources.items():
        problem = check_url(source.get("url"))
        require(problem is None, f"{key}: {problem}")
        require(iso_date(source.get("checked_on")), f"{key}: checked_on must be an ISO date")
        require(source.get("status") in SOURCE_STATUS, f"{key}: invalid source status")
        require(source.get("route") in ROUTES, f"{key}: invalid route")
        if "authority" in source:
            require(source["authority"] in AUTHORITY, f"{key}: invalid authority")
        if "origin" in source:
            require(string(source["origin"]), f"{key}: origin must be a nonempty string")
    for key, claim in claims.items():
        status, evidence = claim.get("status"), claim.get("evidence")
        require(string(claim.get("statement")), f"{key}: statement required")
        require(status in CLAIM_STATUS, f"{key}: invalid claim status")
        require(isinstance(evidence, list), f"{key}: evidence must be a list")
        check_review(claim, key)
        if status != "supported":
            require(string(claim.get("note")), f"{key}: explain {status} claims")
        if status != "unverified":
            require(bool(evidence), f"{key}: {status} needs evidence")
        positions = set()
        for row in evidence:
            require(isinstance(row, dict) and string(row.get("source_id")) and row["source_id"] in sources,
                    f"{key}: unknown source ID")
            require(sources[row["source_id"]]["status"] == "read", f"{key}: unread source is not evidence")
            require(string(row.get("locator")) and (string(row.get("excerpt")) or string(row.get("value"))),
                    f"{key}: evidence needs a locator and excerpt or field value")
            check_review(row, f"{key} evidence")
            if "note" in row:
                require(string(row["note"]), f"{key}: invalid evidence note")
            if status == "conflicting":
                require(row.get("position") in ("supports", "contradicts"), f"{key}: conflict needs positions")
                positions.add(row["position"])
        if status == "conflicting":
            require(len(positions) == 2, f"{key}: conflict must show both positions")
        origins = {sources[r["source_id"]].get("origin", r["source_id"]) for r in evidence}
        if status == "supported" and len(evidence) > 1 and len(origins) == 1:
            warnings.append(f"{key}: all evidence shares one origin; count it once")
    ids = data.get("decision_claim_ids")
    require(isinstance(ids, list), "decision_claim_ids must be a list")
    seen = set()
    for key in ids:
        require(string(key) and key in claims and claims[key]["status"] in ("supported", "inference"),
                "decisions must point to supported claims or labeled inferences")
        require(key not in seen, f"{key}: duplicate decision premise")
        seen.add(key)
        if not claims[key].get("reviewed_by", "").startswith("human:"):
            warnings.append(Reminder(f"{key}: decision premise has no human review yet"))
    return warnings


def index(data):
    """Return (sources_by_id, claims_by_id) for a validated ledger."""
    return ({s["id"]: s for s in data["sources"]}, {c["id"]: c for c in data["claims"]})

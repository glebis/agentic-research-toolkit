#!/usr/bin/env python3
"""Check an evidence ledger's structure, not the truth of its claims."""
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit


def require(condition, message):
    if not condition:
        raise ValueError(message)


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


def validate(data):
    require(isinstance(data, dict) and type(data.get("schema_version")) is int
            and data["schema_version"] == 1, "unsupported schema version")
    require(string(data.get("question")), "question is required")
    sources = records(data.get("sources"), "sources")
    claims = records(data.get("claims"), "claims")
    require(bool(claims), "at least one claim is required")
    for key, source in sources.items():
        link = source.get("url")
        require(string(link), f"{key}: URL required")
        url = urlsplit(link)
        require(url.scheme in ("https", "http") and url.hostname and not url.username
                and not url.password, f"{key}: HTTP(S) URL without user info required")
        checked = source.get("checked_on", "")
        require(isinstance(checked, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", checked)
                and date.fromisoformat(checked), f"{key}: checked_on must be an ISO date")
        require(source.get("status") in ("read", "blocked", "missing"), f"{key}: invalid source status")
        require(source.get("route") in ("browser", "api", "imported"), f"{key}: invalid route")
    for key, claim in claims.items():
        status, evidence = claim.get("status"), claim.get("evidence")
        require(string(claim.get("statement")), f"{key}: statement required")
        require(status in ("supported", "inference", "conflicting", "unverified"), f"{key}: invalid claim status")
        require(isinstance(evidence, list), f"{key}: evidence must be a list")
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
            if status == "conflicting":
                require(row.get("position") in ("supports", "contradicts"), f"{key}: conflict needs positions")
                positions.add(row["position"])
        if status == "conflicting":
            require(len(positions) == 2, f"{key}: conflict must show both positions")
    ids = data.get("decision_claim_ids")
    require(isinstance(ids, list), "decision_claim_ids must be a list")
    for key in ids:
        require(string(key) and key in claims and claims[key]["status"] in ("supported", "inference"),
                "decisions must point to supported claims or labeled inferences")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: check_evidence.py <evidence.json>", file=sys.stderr)
        sys.exit(2)
    try:
        validate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        print(f"Invalid evidence ledger: {exc}", file=sys.stderr)
        sys.exit(1)
    print("Evidence ledger structure is valid. Source meaning still needs review.")

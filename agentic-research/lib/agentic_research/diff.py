"""Compare two ledgers by stable claim ID and say whether the decision is affected.

A source that could not be re-read is a recheck, not a reversal: the previous
observation stays visible and is marked stale.
"""
from . import ledger


def evidence_key(row):
    return (row["source_id"], row["locator"], row.get("excerpt") or row.get("value"), row.get("position"))


def compare(old, new):
    ledger.validate(old)
    ledger.validate(new)
    old_src, old_claims = ledger.index(old)
    new_src, new_claims = ledger.index(new)
    decision = set(old["decision_claim_ids"]) | set(new["decision_claim_ids"])
    changes = []
    for cid in sorted(set(old_claims) | set(new_claims)):
        a, b = old_claims.get(cid), new_claims.get(cid)
        if a is None:
            changes.append({"claim": cid, "kind": "added", "to": b["status"]})
            continue
        if b is None:
            changes.append({"claim": cid, "kind": "removed", "from": a["status"]})
            continue
        stale = sorted({r["source_id"] for r in a["evidence"]
                        if new_src.get(r["source_id"], {}).get("status", "missing") != "read"})
        if a["status"] != b["status"]:
            kind = "recheck" if stale and b["status"] == "unverified" else "status"
            changes.append({"claim": cid, "kind": kind, "from": a["status"], "to": b["status"], "stale_sources": stale})
        elif {evidence_key(r) for r in a["evidence"]} != {evidence_key(r) for r in b["evidence"]}:
            changes.append({"claim": cid, "kind": "evidence", "status": b["status"]})
        elif stale:
            changes.append({"claim": cid, "kind": "recheck", "stale_sources": stale})
    for c in changes:
        c["decision"] = c["claim"] in decision
    # Affected: a premise changed status, disappeared, or the premise list itself changed.
    # Changed evidence with the same status is not a reversal; it lists the premise for review.
    affected = any(c["decision"] and c["kind"] in ("status", "removed") for c in changes)
    affected |= set(old["decision_claim_ids"]) != set(new["decision_claim_ids"])
    return {"changes": changes, "decision_affected": affected,
            "review": [c["claim"] for c in changes if c["decision"] and c["kind"] == "evidence"],
            "rechecks": [c["claim"] for c in changes if c["kind"] == "recheck"]}


def standings_delta(old_sl, new_sl):
    """Candidate standings that moved between two shortlist evaluations."""
    before = {s.candidate["id"]: s.status for s in old_sl.standings}
    return [{"candidate": s.candidate["id"], "from": before.get(s.candidate["id"]), "to": s.status}
            for s in new_sl.standings if before.get(s.candidate["id"]) != s.status]

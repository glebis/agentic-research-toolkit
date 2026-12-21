"""Compare two ledgers by stable claim ID and say whether the decision is affected.

A source that could not be re-read is a recheck, not a reversal: the previous
observation stays visible and is marked stale.
"""
from . import ledger


def evidence_key(row, sources):
    """Everything an evidence row asserts, including the identity of its source."""
    src = sources.get(row["source_id"], {})
    return (row["source_id"], src.get("url"), row["locator"], row.get("excerpt"),
            row.get("value"), row.get("position"), row.get("reviewed_by"), row.get("note"))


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
        if a.get("reviewed_by") != b.get("reviewed_by"):
            changes.append({"claim": cid, "kind": "reviewer",
                            "from": a.get("reviewed_by"), "to": b.get("reviewed_by")})
        if a["status"] != b["status"]:
            if stale and b["status"] == "unverified":
                changes.append({"claim": cid, "kind": "recheck", "from": a["status"],
                                "to": b["status"], "stale_sources": stale})
                continue
            changes.append({"claim": cid, "kind": "status", "from": a["status"], "to": b["status"]})
        elif a["statement"] != b["statement"]:
            changes.append({"claim": cid, "kind": "statement", "from": a["statement"], "to": b["statement"]})
        elif ({evidence_key(r, old_src) for r in a["evidence"]}
              != {evidence_key(r, new_src) for r in b["evidence"]}):
            changes.append({"claim": cid, "kind": "evidence", "status": b["status"]})
        # Replacing evidence or rewording a claim cannot clear a failed refresh.
        if stale:
            changes.append({"claim": cid, "kind": "recheck", "stale_sources": stale})
    for c in changes:
        c["decision"] = c["claim"] in decision
    # Affected: a premise changed status or wording, disappeared, or the premise list changed.
    # The diff cannot judge meaning, so a reworded premise counts as affected. Changed evidence
    # (excerpt, value, locator or source URL) with the same status lists the premise for review.
    affected = any(c["decision"] and c["kind"] in ("status", "statement", "removed") for c in changes)
    affected |= any(c["decision"] and c["kind"] == "reviewer"
                    and (c["from"] or "").startswith("human:")
                    and not (c["to"] or "").startswith("human:") for c in changes)
    affected |= set(old["decision_claim_ids"]) != set(new["decision_claim_ids"])
    return {"changes": changes, "decision_affected": affected,
            "review": sorted({c["claim"] for c in changes if c["decision"]
                              and c["kind"] in ("evidence", "statement", "reviewer")}),
            "rechecks": [c["claim"] for c in changes if c["kind"] == "recheck"]}


def standings_delta(old_sl, new_sl):
    """Candidate standings that moved between two shortlist evaluations."""
    before = {s.candidate["id"]: s.status for s in old_sl.standings}
    return [{"candidate": s.candidate["id"], "from": before.get(s.candidate["id"]), "to": s.status}
            for s in new_sl.standings if before.get(s.candidate["id"]) != s.status]

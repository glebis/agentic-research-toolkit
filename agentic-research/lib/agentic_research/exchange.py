"""One portable JSON file generated from a ledger or a shortlist, for other agents and tools.

The export is a snapshot. Edit evidence.json or shortlist.json and export again: the
verdicts, the check result and the review list are computed here, never typed by hand.
Paths of saved pages stay out, because the pages do not travel with the file.
"""
import datetime
import hashlib
import json
import sys
from pathlib import Path

from . import ledger, pagecheck, shortlist

SCHEMA = "agentic-research/research@1"
SOURCE_KEYS = ("id", "url", "title", "checked_on", "status", "route", "authority", "origin")
CLAIM_KEYS = ("id", "statement", "status", "note", "reviewed_by", "reviewed_at")
ROW_KEYS = ("source_id", "locator", "excerpt", "value", "position", "note", "reviewed_by", "reviewed_at")
CRITERION_KEYS = ("id", "title", "unit", "min", "max")


def pick(record, keys):
    return {k: record[k] for k in keys if record.get(k) is not None}


def origin(path):
    path = Path(path)
    return {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def left_out(book):
    """Fields the format has no place for, so an export never drops them silently."""
    known = {"sources": set(SOURCE_KEYS) | {"saved"}, "claims": set(CLAIM_KEYS) | {"evidence"}}
    extra = {f"{group}.{k}" for group, keys in known.items() for row in book[group] for k in row if k not in keys}
    extra |= {f"evidence.{k}" for c in book["claims"] for row in c["evidence"] for k in row if k not in ROW_KEYS}
    return sorted(extra)


def build(path, answer=None, now=None):
    """Return (package, notes) for a ledger or shortlist file."""
    path = Path(path)
    data = shortlist.read_json(path)
    is_shortlist = isinstance(data, dict) and "schema" in data
    inputs, base = [origin(path)], path.parent
    if is_shortlist:
        sl = shortlist.load(path)
        book, review = sl.ledger, list(sl.warnings)
        if isinstance(data["ledger"], str):
            inputs.append(origin(base / data["ledger"]))
            base = (base / data["ledger"]).parent
    else:
        book, review = data, ledger.validate(data)
    checked, problems = pagecheck.check(book, base)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    out = {
        "schema": SCHEMA,
        "kind": "shortlist" if is_shortlist else "evidence",
        "exported_at": now.isoformat(timespec="seconds"),
        "inputs": inputs,
        "question": data["question"],
    }
    if is_shortlist:
        out.update(title=data["title"], scope=data["scope"], date=data["date"])
    answer = answer if answer is not None else data.get("decision") if is_shortlist else None
    if answer:
        out["answer"] = answer
    out["answer_claim_ids"] = book["decision_claim_ids"]
    out["claims"] = [{**pick(c, CLAIM_KEYS), "evidence": [pick(r, ROW_KEYS) for r in c["evidence"]]}
                     for c in book["claims"]]
    out["sources"] = [pick(s, SOURCE_KEYS) for s in book["sources"]]
    if is_shortlist:
        out["shortlist"] = {
            "criteria": [pick(rule, CRITERION_KEYS) for rule in sl.criteria.values()],
            "candidates": [{**pick(s.candidate, ("id", "name", "note")), "verdict": pagecheck.LABEL[s.status],
                            "fails": s.failed, "unknown": s.unknown,
                            "values": {k: {"value": o["value"], "claim_id": o["claim"]}
                                       for k, o in s.candidate.get("observations", {}).items()
                                       if k not in s.unknown}}
                           for s in sl.standings]}
    out["check"] = {"evidence_values": sum(len(c["evidence"]) for c in book["claims"]),
                    "looked_up": checked, "review": review + problems}
    dropped = left_out(book)
    return out, [f"left out, no place in the format: {', '.join(dropped)}"] if dropped else []


def register(sub):
    p = sub.add_parser("export", help="write one JSON file for other agents and tools")
    p.add_argument("input", type=Path, help="evidence.json or shortlist.json")
    p.add_argument("output", type=Path)
    p.add_argument("--answer", type=Path, metavar="FILE", help="text file with the written answer")
    p.set_defaults(fn=run)


def run(a):
    if a.output.exists() and a.output.resolve() == a.input.resolve():
        raise ValueError("the export would overwrite its input")
    answer = a.answer.read_text(encoding="utf-8").strip() if a.answer else None
    out, notes = build(a.input, answer)
    a.output.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for line in out["check"]["review"] + notes:
        print(f"review: {line}", file=sys.stderr)
    print(a.output)

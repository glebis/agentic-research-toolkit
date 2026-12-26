"""ar: research routes, evidence checks and reports. Run routes for local prerequisites."""
import argparse
import json
import sys
from pathlib import Path

from . import diff, gates, ledger, pictures, report, shortlist


def dump(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_check(a):
    warnings = ledger.validate(shortlist.read_json(a.ledger))
    for w in warnings:
        print(f"review: {w}", file=sys.stderr)
    print("Evidence ledger structure is valid. Source meaning still needs review.")


def cmd_gate(a):
    sl = shortlist.load(a.shortlist)
    if a.json:
        dump(shortlist.summary(sl))
        return
    for s in sl.standings:
        why = [f"fails {k}" for k in s.failed] + [f"unverified {k}" for k in s.unknown]
        print(f"{s.status:9} {s.candidate['name']}" + (f"  ({'; '.join(why)})" if why else ""))
    for w in sl.warnings:
        print(f"review: {w}", file=sys.stderr)


def cmd_report(a):
    doc = report.load(a.document)
    a.output.write_text(report.render(doc, a.style, a.review_url, pictures.load(a.pictures) if a.pictures else None), encoding="utf-8")
    for w in doc.warnings:
        print(f"review: {w}", file=sys.stderr)
    print(a.output)


def cmd_diff(a):
    result = diff.compare(shortlist.read_json(a.old), shortlist.read_json(a.new))
    if a.old_shortlist and a.new_shortlist:
        result["standings"] = diff.standings_delta(shortlist.load(a.old_shortlist), shortlist.load(a.new_shortlist))
    dump(result)


def main(argv=None):
    p = argparse.ArgumentParser(prog="ar", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="validate an evidence ledger")
    c.add_argument("ledger", type=Path)
    c.set_defaults(fn=cmd_check)
    g = sub.add_parser("gate", help="apply hard gates to a shortlist")
    g.add_argument("shortlist", type=Path)
    g.add_argument("--json", action="store_true")
    g.set_defaults(fn=cmd_gate)
    r = sub.add_parser("report", help="render a shortlist, or findings with charts, as standalone HTML")
    r.add_argument("document", type=Path, help="shortlist.json or findings.json")
    r.add_argument("output", type=Path)
    r.add_argument("--style", choices=report.STYLES, help="default: swiss for a shortlist, tufte for findings")
    r.add_argument("--review-url", help="link the evidence check to a review page (https URL or relative path)")
    r.add_argument("--pictures", type=Path, help="pictures.json with an optional cover and section illustrations")
    r.set_defaults(fn=cmd_report)
    d = sub.add_parser("diff", help="compare two ledgers by claim ID")
    d.add_argument("old", type=Path)
    d.add_argument("new", type=Path)
    d.add_argument("--old-shortlist", type=Path)
    d.add_argument("--new-shortlist", type=Path)
    d.set_defaults(fn=cmd_diff)
    for register in extensions():
        register(sub)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except (OSError, ValueError) as exc:  # LedgerError, GateError and JSON errors are ValueErrors
        print(f"ar {a.cmd}: {exc}", file=sys.stderr)
        return 1
    return 0


def extensions():
    """Subcommand modules; each exposes register(subparsers). Imported directly so a
    broken module fails loudly instead of silently dropping its commands."""
    from . import authority, browser, catalogue, claims, dr, firsthand, layout, papers, pictures, plan, public, routes, runs, search, stats, vault
    modules = (routes, plan, public, stats, papers, search, dr, browser, firsthand, runs, claims, authority, catalogue, vault, layout, pictures)
    return [m.register for m in modules]

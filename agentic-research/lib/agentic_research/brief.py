"""Executive summary: an authored `brief` on a shortlist, tied to ledger claims.

The brief is written by a person or an agent after gating. This module checks that
its reasons cite real claims and that it recommends only candidates that passed,
then renders one page for the decision maker with the evidence behind it.
"""
from datetime import date
from html import escape
from pathlib import Path
from string import Template

from . import gates, ledger
from .urls import check_url

TEXT = ("headline", "ask")
OPTIONAL_TEXT = ("decider",)
LISTS = ("reasons", "cost", "risks", "unknowns", "reverse_if")
KEYS = {*TEXT, *OPTIONAL_TEXT, *LISTS, "decide_by", "recommends"}
HEADINGS = {"reasons": "Why", "cost": "Cost", "risks": "Risks", "unknowns": "Still unknown",
            "reverse_if": "What would change this advice"}


def items(brief, key):
    """Normalise a list of strings or {"text", "claims"} objects to (text, claim IDs) pairs."""
    rows = brief.get(key, [])
    if not isinstance(rows, list):
        raise gates.GateError(f"brief.{key} must be a list")
    out = []
    for row in rows:
        row = {"text": row} if isinstance(row, str) else row
        if not isinstance(row, dict) or not ledger.string(row.get("text")) or set(row) - {"text", "claims"}:
            raise gates.GateError(f"brief.{key}: each item is a string or an object with text and claims")
        cited = row.get("claims", [])
        if not isinstance(cited, list) or not all(isinstance(c, str) for c in cited):
            raise gates.GateError(f"brief.{key}: claims must be a list of ledger claim IDs")
        out.append((row["text"], list(dict.fromkeys(cited))))
    return out


def validate(brief, claims, standings):
    """Raise GateError on a malformed brief; return review warnings."""
    if not isinstance(brief, dict):
        raise gates.GateError("brief must be an object")
    unexpected = sorted(set(brief) - KEYS)
    if unexpected:
        raise gates.GateError(f"brief: unknown field {unexpected[0]!r}")
    for key in TEXT:
        if not ledger.string(brief.get(key)):
            raise gates.GateError(f"brief.{key} is required")
    for key in OPTIONAL_TEXT:
        if key in brief and not ledger.string(brief[key]):
            raise gates.GateError(f"brief.{key} must be text")
    if "decide_by" in brief and not ledger.iso_date(brief["decide_by"]):
        raise gates.GateError("brief.decide_by must be an ISO date")
    warnings = []
    for key in LISTS:
        for text, cited in items(brief, key):
            if key == "reasons" and not cited:
                raise gates.GateError(f"brief.reasons: cite at least one ledger claim for {text!r}")
            for cid in cited:
                if cid not in claims:
                    raise gates.GateError(f"brief.{key}: unknown claim {cid!r}")
                if claims[cid]["status"] != "supported":
                    warnings.append(f"brief.{key}: claim {cid} is {claims[cid]['status']}")
    if not items(brief, "reasons"):
        raise gates.GateError("brief.reasons is required")
    warnings.extend(f"brief: {key} not stated" for key in LISTS if not items(brief, key))
    status = {s.candidate["id"]: s.status for s in standings}
    recommends = brief.get("recommends", [])
    if not isinstance(recommends, list) or not all(isinstance(c, str) for c in recommends):
        raise gates.GateError("brief.recommends must be a list of candidate IDs")
    for cid in recommends:
        if cid not in status:
            raise gates.GateError(f"brief.recommends: unknown candidate {cid!r}")
        if status[cid] != gates.ELIGIBLE:
            warnings.append(f"brief recommends {cid}, gate {status[cid]}")
    return warnings


def long_date(value):
    return date.fromisoformat(value).strftime("%d %B %Y").lstrip("0")


def render(sl, review_url=None):
    from . import report  # report imports shortlist, which imports this module
    brief = sl.data.get("brief")
    if brief is None:
        raise ValueError("this shortlist has no brief; add one with headline, ask and reasons (see the shortlist format)")
    if review_url and check_url(review_url, https_only=True) is not None and not report.RELATIVE.fullmatch(review_url):
        raise ValueError("review_url must be an https URL or a relative path")
    cited = list(dict.fromkeys(
        [c for key in LISTS for _, ids in items(brief, key) for c in ids]
        + [c for s in sl.standings for c in s.claim_ids]))
    number = {cid: n for n, cid in enumerate(cited, start=1)}

    def refs(ids):
        return "".join(f' <a class="ref" href="#claim-{number[c]}" aria-label="Evidence {number[c]}">[{number[c]}]</a>'
                       for c in ids)

    def marks(ids):
        odd = sorted({sl.claims[c]["status"] for c in ids} - {"supported"})
        return "".join(f' <span class="mark">{escape(m)}</span>' for m in odd)

    def block(key):
        rows = items(brief, key)
        body = ("<ul>" + "".join(f"<li>{escape(t)}{refs(c)}{marks(c)}</li>" for t, c in rows) + "</ul>"
                if rows else '<p class="missing">Not stated</p>')
        return f'<section class="part part-{key}"><h2>{HEADINGS[key]}</h2>{body}</section>'

    terms = [("Decision for", brief.get("decider"))]
    if "decide_by" in brief:
        terms.append(("Decide by", long_date(brief["decide_by"])))
    terms = "".join(f"<p>{label} {escape(value)}</p>" for label, value in terms if value)
    c = report.checks(sl)
    status = [sl.claims[i]["status"] for i in cited]
    used = list(dict.fromkeys(r["source_id"] for i in cited for r in sl.claims[i]["evidence"]))
    c.update(cited=len(cited), claims={s: status.count(s) for s in set(status)}, sources=len(used),
             sources_read=sum(sl.sources[s].get("status") == "read" for s in used))
    # The deciding-claims line already counts missing human reviews; keep the other warnings.
    c["warning_details"] = [w for w in c["warning_details"] if not w.endswith("no human review yet")]
    c["warnings"] = len(c["warning_details"])
    data = sl.data
    return Template((report.TEMPLATES / "summary.html").read_text(encoding="utf-8")).substitute(
        title=escape(brief["headline"]), date=long_date(data["date"]), question=escape(data["question"]),
        ask=escape(brief["ask"]), terms=terms, options=options(sl, refs), scope=escape(data["scope"]),
        parts="\n".join(block(k) for k in LISTS), checks=report.checks_html(c, review_url),
        evidence="\n".join(evidence(sl, cid, number[cid]) for cid in cited))


def options(sl, refs):
    from .report import STATES
    from .shortlist import limit_text, show
    head = "".join(f'<th scope="col">{escape(r["title"])}<small>{escape(limit_text(r))}</small></th>'
                   for r in sl.criteria.values())
    rows = []
    for s in sl.standings:
        seen = s.candidate.get("observations", {})
        cells = []
        for key, rule in sl.criteria.items():
            text = "Unverified" if key in s.unknown else show(s.values.get(key), rule)
            claim = seen.get(key, {}).get("claim")
            fail = ' class="fail"' if key in s.failed else ""
            cells.append(f'<td{fail} data-label="{escape(rule["title"], quote=True)}">{escape(text)}{refs([claim] if claim else [])}</td>')
        rows.append(f'<tr class="{s.status}"><th scope="row">{escape(s.candidate["name"])}</th>{"".join(cells)}'
                    f'<td data-label="Result">{STATES[s.status]}</td></tr>')
    return (f'<table><thead><tr><th scope="col">Option</th>{head}<th scope="col">Result</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def evidence(sl, cid, n):
    claim = sl.claims[cid]
    rows = []
    for row in claim["evidence"]:
        source = sl.sources[row["source_id"]]
        problem = check_url(source["url"], https_only=True)
        if problem:
            raise ValueError(f"{row['source_id']}: {problem}")
        said = f'<q>{escape(row["excerpt"])}</q>' if row.get("excerpt") else f'Recorded: {escape(str(row.get("value", "")))}'
        rows.append(f'<p>{said}</p><p class="source"><a href="{escape(source["url"], quote=True)}">'
                    f'{escape(source.get("title", row["source_id"]))}</a>, {escape(row["locator"])}, '
                    f'checked {long_date(source["checked_on"])}</p>')
    who = claim.get("reviewed_by", "")
    who = {"human": "confirmed by a person", "agent": "reviewed by an agent"}.get(who.split(":")[0], "not reviewed")
    note = f'<p>{escape(claim["note"])}</p>' if claim.get("note") else ""
    return (f'<li id="claim-{n}"><h3>{escape(claim["statement"])}</h3>{"".join(rows)}{note}'
            f'<p class="source">{escape(claim["status"].capitalize())}, {who}</p></li>')


def cmd_summary(a):
    from . import shortlist
    sl = shortlist.load(a.shortlist)
    a.output.write_text(render(sl, a.review_url), encoding="utf-8")
    print(a.output)


def register(sub):
    p = sub.add_parser("summary", help="render a shortlist's brief as a one-page executive summary with its evidence")
    p.add_argument("shortlist", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--review-url", help="link the evidence check to a review page (https URL or relative path)")
    p.set_defaults(fn=cmd_summary)

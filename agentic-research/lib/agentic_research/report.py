"""Render a checked shortlist as a standalone Swiss or Tufte HTML report."""
import re
from datetime import date
from html import escape
from pathlib import Path
from string import Template

from .shortlist import limit_text, show
from .urls import check_url

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
STYLES = ("swiss", "tufte")
STATES = {"eligible": "Eligible for trial", "excluded": "Excluded for this trial", "pending": "Pending evidence"}


RELATIVE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*(?:#[A-Za-z0-9_-]+)?")


def checks(sl):
    """How well the evidence behind this shortlist was checked, counted from its ledger."""
    cited = list(dict.fromkeys(cid for s in sl.standings for cid in s.claim_ids))
    claims = {}
    for cid in cited:
        status = sl.claims[cid]["status"]
        claims[status] = claims.get(status, 0) + 1
    premises = [sl.claims[c] for c in sl.ledger.get("decision_claim_ids", []) if c in sl.claims]
    reviewers = [p.get("reviewed_by", "") for p in premises]
    sources = list(dict.fromkeys(sid for s in sl.standings for sid in sl.source_ids(s)))
    return {
        "claims": claims, "cited": len(cited), "premises": len(premises),
        "by_person": sum(r.startswith("human:") for r in reviewers),
        "by_agent_only": sum(r.startswith("agent:") for r in reviewers),
        "unreviewed": sum(not r for r in reviewers),
        "sources": len(sources), "sources_read": sum(sl.sources[s].get("status") == "read" for s in sources),
        "warnings": len(sl.warnings), "warning_details": list(sl.warnings),
    }


def checks_html(c, review_url=None):
    other = ", ".join(f"{n} {status}" for status, n in sorted(c["claims"].items()) if status != "supported")
    lines = [f'{c["cited"]} claims cited, {c["claims"].get("supported", 0)} supported' + (f" ({other})" if other else "")]
    if c["premises"]:
        line = f'{c["by_person"]} of {c["premises"]} deciding claims confirmed by a person'
        rest = [f'{c["by_agent_only"]} reviewed by an agent only' if c["by_agent_only"] else "",
                f'{c["unreviewed"]} not reviewed' if c["unreviewed"] else ""]
        lines.append(line + "".join(f"; {r}" for r in rest if r))
    unread = c["sources"] - c["sources_read"]
    lines.append(f'{c["sources"]} sources, all read' if not unread else f'{c["sources"]} sources, {unread} not read')
    warnings = c.get("warning_details", ())
    count = max(c.get("warnings", 0), len(warnings))
    if count:
        lines.append(f"{count} review warning" + ("s" if count != 1 else ""))
        lines.extend(warnings)
    settled = (not count and c["premises"] and c["by_person"] == c["premises"]
               and not unread and c["claims"].get("supported", 0) == c["cited"])
    items = "".join(f"<li>{escape(x)}</li>" for x in lines)
    link = f'<a class="checks-link" href="{escape(review_url, quote=True)}">Review every citation →</a>' if review_url else ""
    tone = "checks" if settled else "checks checks-open"
    return (f'<aside class="{tone}" aria-label="Evidence check"><p class="checks-title">Evidence check</p>'
            f"<ul>{items}</ul>{link}</aside>")


def render(sl, style="swiss", review_url=None):
    if style not in STYLES:
        raise ValueError(f"style must be one of {STYLES}")
    if review_url and check_url(review_url, https_only=True) is not None and not RELATIVE.fullmatch(review_url):
        raise ValueError("review_url must be an https URL or a relative path")
    cited = []
    for standing in sl.standings:
        for sid in sl.source_ids(standing):
            if sid not in cited:
                cited.append(sid)
    numbered = {sid: n for n, sid in enumerate(cited, start=1)}
    articles = [article(sl, s, numbered, sidenotes=style == "tufte") for s in sl.standings]
    lines = []
    for sid in cited:
        source = sl.sources[sid]
        problem = check_url(source["url"], https_only=True)
        if problem:
            raise ValueError(f"{sid}: {problem}")
        label = f'{source.get("title", sid)} · checked {source["checked_on"]}'
        link = escape(source["url"], quote=True)
        lines.append(f'<li id="src-{numbered[sid]}">{escape(label)}<a class="source-url" href="{link}">{link}</a></li>')
    data = sl.data
    return Template((TEMPLATES / f"{style}.html").read_text(encoding="utf-8")).substitute(
        title=escape(data["title"]), edition=escape(date.fromisoformat(data["date"]).strftime("%d %b %Y").lstrip("0")),
        question=escape(data["question"]), scope=escape(data["scope"]), decision=escape(data["decision"]),
        results="\n".join(articles), sources="\n".join(lines), checks=checks_html(checks(sl), review_url),
    )


def article(sl, standing, numbered, *, sidenotes):
    cand = standing.candidate
    parts = [f"{rule['title']}: {show(standing.values.get(key), rule) if key not in standing.unknown else 'Unverified'}"
             for key, rule in sl.criteria.items()]
    reasons = [f"Outside the limit for {sl.criteria[k]['title'].lower()} ({limit_text(sl.criteria[k])})." for k in standing.failed]
    refs = sl.source_ids(standing)
    links = " ".join(f'<a href="#src-{numbered[r]}" aria-label="Source {numbered[r]}">[{numbered[r]}]</a>' for r in refs)
    body = " ".join(filter(None, (*reasons, cand.get("note", ""))))
    content = (
        f'<p class="status">{STATES[standing.status]}</p>'
        f'<h3>{escape(cand["name"])}</h3>'
        f'<p class="metric">{escape(" · ".join(parts))}</p>'
        f'<p>{escape(body)} <span class="refs">{links}</span></p>'
    )
    if not sidenotes:
        return f'<article class="result" id="{cand["id"]}">{content}</article>'
    notes = []
    for cid in standing.claim_ids:
        claim = sl.claims[cid]
        for row in claim["evidence"]:
            n = numbered[row["source_id"]]
            quote = row.get("excerpt") or row.get("value")
            notes.append(f'<p><b><a href="#src-{n}">[{n}]</a> {escape(row["locator"])}</b> {escape(quote)}</p>')
    aside = f'<aside class="sidenote" aria-label="Evidence notes">{"".join(notes)}</aside>' if notes else ""
    return f'<article class="result" id="{cand["id"]}"><div class="result-copy">{content}</div>{aside}</article>'

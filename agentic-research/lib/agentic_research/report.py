"""Render a checked shortlist as a standalone Swiss or Tufte HTML report."""
from datetime import date
from html import escape
from pathlib import Path
from string import Template

from .shortlist import limit_text, show
from .urls import check_url

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
STYLES = ("swiss", "tufte")
STATES = {"eligible": "Eligible for trial", "excluded": "Excluded for this trial", "pending": "Pending evidence"}


def render(sl, style="swiss"):
    if style not in STYLES:
        raise ValueError(f"style must be one of {STYLES}")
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
        results="\n".join(articles), sources="\n".join(lines),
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

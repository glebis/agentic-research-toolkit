"""Render a checked shortlist (Swiss, Tufte or executive summary) or findings with charts (Tufte) as standalone HTML."""
import base64
import re
from datetime import date
from html import escape
from pathlib import Path
from string import Template

from . import brief, charts, findings, pictures, shortlist
from .shortlist import limit_text, show
from .urls import check_url

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
STYLES = ("swiss", "tufte")  # and "summary", which needs a brief and is rendered by brief.py
STATES = {"eligible": "Eligible for trial", "excluded": "Excluded for this trial", "pending": "Pending evidence"}


GARAMOND = (("EB Garamond", "font-style:normal;font-weight:400 800", "ebgaramond.woff2"),
            ("EB Garamond", "font-style:italic;font-weight:400 800", "ebgaramond-italic.woff2"))


def fontfaces(fonts=GARAMOND):
    """The fonts inside the page, so a report stays one file and looks the same on a computer without them."""
    rule = '@font-face{font-family:"%s";%s;font-display:swap;src:url(data:font/woff2;base64,%s) format("woff2")}'
    return "\n".join(rule % (family, look, base64.b64encode((TEMPLATES / "fonts" / name).read_bytes()).decode("ascii"))
                     for family, look, name in fonts)


def chart_styles():
    return (TEMPLATES / "charts.css").read_text(encoding="utf-8").rstrip()


RELATIVE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*(?:#[A-Za-z0-9_-]+)?")


def load(path):
    """Open a shortlist or findings by its schema."""
    data = shortlist.read_json(path)
    kind = findings if isinstance(data, dict) and data.get("schema") == findings.SCHEMA else shortlist
    return kind.build(data, base=Path(path).parent)


def source_ids(doc, claim_ids):
    return list(dict.fromkeys(row["source_id"] for cid in claim_ids for row in doc.claims[cid]["evidence"]))


def checks(sl, cited=None):
    """How well the evidence behind this report was checked, counted from its ledger."""
    cited = cited or (sl.claim_ids if isinstance(sl, findings.Findings) else list(dict.fromkeys(cid for s in sl.standings for cid in s.claim_ids)))
    claims = {}
    for cid in cited:
        status = sl.claims[cid]["status"]
        claims[status] = claims.get(status, 0) + 1
    premises = [sl.claims[c] for c in sl.ledger.get("decision_claim_ids", []) if c in sl.claims]
    reviewers = [p.get("reviewed_by", "") for p in premises]
    sources = source_ids(sl, cited)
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
    noun = "source" if c["sources"] == 1 else "sources"
    lines.append(f'{c["sources"]} {noun}, ' + (f"{unread} not read" if unread else "all read" if c["sources"] != 1 else "read"))
    warnings = c.get("warning_details", ())
    count = max(c.get("warnings", 0), len(warnings))
    if count:
        lines.append(f"{count} review warning" + ("s" if count != 1 else ""))
        grouped = {}  # one line per kind of warning, so a long ledger does not push the answer down
        for warning in warnings:
            cid, _, reason = warning.partition(": ")
            grouped.setdefault(reason or cid, []).append(cid if reason else "")
        lines.extend(f"{', '.join(ids)}: {reason}" if ids[0] else reason for reason, ids in grouped.items())
    settled = (not count and c["premises"] and c["by_person"] == c["premises"]
               and not unread and c["claims"].get("supported", 0) == c["cited"])
    items = "".join(f"<li>{escape(x)}</li>" for x in lines)
    link = f'<a class="checks-link" href="{escape(review_url, quote=True)}">Review every citation →</a>' if review_url else ""
    tone = "checks" if settled else "checks checks-open"
    return (f'<aside class="{tone}" aria-label="Evidence check"><p class="checks-title">Evidence check</p>'
            f"<ul>{items}</ul>{link}</aside>")


WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def count(n, noun):
    return f"{WORDS[n] if n < len(WORDS) else n} {noun}{'' if n == 1 else 's'}"


def checks_note(c, review_url=None):
    """The evidence check as a margin note: a sentence or two, plus any warning a reader must act on."""
    supported, read = c["claims"].get("supported", 0), c["sources_read"]
    sources = count(c["sources"], "source")
    if supported == c["cited"]:
        said = f"{count(c['cited'], 'claim')} from {sources}, {'all' if c['cited'] > 1 else 'and'} supported."
    else:
        rest = ", ".join(f"{WORDS[n] if n < len(WORDS) else n} {ANOTHER[status]}" for status, n in sorted(c["claims"].items()) if status != "supported")
        said = f"{count(c['cited'], 'claim')} from {sources}: {WORDS[supported] if supported < len(WORDS) else supported} supported, {rest}."
    lines = [said[0].upper() + said[1:]]
    if read < c["sources"]:
        lines.append(f"{count(c['sources'] - read, 'source').capitalize()} could not be read.")
    if c["premises"]:
        rests, person, agent = count(c["premises"], "claim"), c["by_person"], c["by_agent_only"]
        if person == c["premises"]:
            lines.append(f"A person confirmed the {rests} behind the answer.")
        elif person:
            lines.append(f"A person confirmed {WORDS[person] if person < len(WORDS) else person} of the {rests} behind the answer.")
        elif agent == c["premises"]:
            lines.append(f"An agent checked the {rests} behind the answer; a person has yet to confirm {'it' if agent == 1 else 'them'}.")
        else:
            lines.append(f"The {rests} behind the answer still need{'s' if c['premises'] == 1 else ''} a review.")
    # The missing human review is already said above; everything else is shown word for word.
    alerts = [w for w in c["warning_details"] if not w.endswith("decision premise has no human review yet")]
    alert = "".join(f'<p class="alert">{escape(w)}</p>' for w in alerts)
    link = f'<p><a href="{escape(review_url, quote=True)}">Review every citation</a></p>' if review_url else ""
    return f'<aside class="sidenote" aria-label="Evidence check"><p>{escape(" ".join(lines))}</p>{alert}{link}</aside>'


ANOTHER = {"inference": "inferred", "conflicting": "disputed", "unverified": "unverified"}


def rich(value):
    """Escaped text in which **words** carry the highlight."""
    return re.sub(r"\*\*(.+?)\*\*", r"<mark>\1</mark>", escape(value))


def key_findings(doc):
    """Every figure's finding on one line each, with its number, linked to the figure."""
    drawn = doc.figures
    if len(drawn) < 2:
        return ""
    def unit(key):
        return f'<small>{escape(key["unit"])}</small>' if key["unit"] else ""

    items = "".join(
        f'<li><a href="#fig-{c.id}">'
        + (f'<span class="number">{escape(c.key["value"])}{unit(c.key)}</span><span class="of">{escape(c.key["label"])}</span>' if c.key else "")
        + f'<span class="finding">{escape(c.key.get("finding") or c.title)}</span></a></li>' for c in drawn)
    return f'<ol class="findings" aria-label="Key findings">{items}</ol>'


def render(sl, style=None, review_url=None, pics=None):
    is_findings = isinstance(sl, findings.Findings)
    style = style or ("tufte" if is_findings else "swiss")
    if style not in (*STYLES, "summary"):
        raise ValueError(f"style must be one of {(*STYLES, 'summary')}")
    if is_findings and style != "tufte":
        raise ValueError("findings render with --style tufte")
    if style == "summary":
        if pics:
            raise ValueError("an executive summary takes no pictures; use swiss or tufte")
        return brief.render(sl, review_url)
    if review_url and check_url(review_url, https_only=True) is not None and not RELATIVE.fullmatch(review_url):
        raise ValueError("review_url must be an https URL or a relative path")
    if pics:
        headings = [part.heading for part in sl.sections] if is_findings else []
        for heading in pics.sections:
            if heading not in headings:
                raise ValueError(f"pictures: no section is called {heading!r}" if is_findings else "pictures: a shortlist takes a cover only")
    cited = source_ids(sl, sl.claim_ids if is_findings else [cid for s in sl.standings for cid in s.claim_ids])
    numbered = Citations(cited, sl.sources)
    if is_findings:
        body = "\n".join(section(sl, part, n, numbered, pics) for n, part in enumerate(sl.sections, start=1))
    else:
        body = "\n".join(article(sl, s, numbered, sidenotes=style == "tufte") for s in sl.standings)
        if style == "tufte":
            body = shortlist_section(sl, body, numbered)
    data = sl.data
    note, lead = (checks_note if style == "tufte" else checks_html)(checks(sl), review_url), is_findings and data.get("lead")
    if lead:
        if pics and pics.cover:
            raise ValueError("a report opens with a cover or a lead figure; remove one")
        chart = sl.figures[0]
        note += charts.figure(chart, "Figure 1. ", refs(source_ids(sl, chart.claim_ids), numbered), lead=True)
    answer = rich(data["answer"]) if is_findings else escape(data["decision"])
    if is_findings:
        answer += refs(source_ids(sl, sl.ledger["decision_claim_ids"]), numbered)
    return Template((TEMPLATES / f"{style}.html").read_text(encoding="utf-8")).substitute(
        fonts=fontfaces() if style == "tufte" else "", charts=chart_styles() if style == "tufte" else "",
        title=escape(data["title"]), edition=escape(date.fromisoformat(data["date"]).strftime("%d %b %Y").lstrip("0")),
        question=escape(data["question"]), scope=escape(data["scope"]), decision=answer,
        decision_heading="Answer" if is_findings else "Recommendation", results=body, sources=source_list(sl, numbered),
        checks=note,
        findings=key_findings(sl) if is_findings else "",
        cover=pictures.cover_html(pics), credit=pictures.credit_html(pics),
        layout=pictures.body_attributes(pics),
    )


class Citations(dict):
    """The number of each cited source, in order of first use."""

    def __init__(self, cited, sources):
        super().__init__((sid, n) for n, sid in enumerate(cited, start=1))
        self.titles = {sid: sources[sid].get("title", sid) for sid in cited}

    def mark(self, sid):
        return cite(f"src-{self[sid]}", self[sid], "Source", self.titles[sid])


def cite(target, n, kind, title):
    """A raised number that links to its evidence and shows what it is on hover and focus."""
    title = escape(title, quote=True)
    return f'<a class="cite" href="#{target}" aria-label="{kind} {n}: {title}" data-source="{title}">{n}</a>'


def source_list(doc, numbered):
    lines = []
    for sid, n in numbered.items():
        source = doc.sources[sid]
        problem = check_url(source["url"], https_only=True)
        if problem:
            raise ValueError(f"{sid}: {problem}")
        label = f'{source.get("title", sid)} · checked {source["checked_on"]}'
        link = escape(source["url"], quote=True)
        lines.append(f'<li id="src-{n}">{escape(label)}<a class="source-url" href="{link}">{link}</a></li>')
    return "\n".join(lines)


def refs(ids, numbered):
    links = ", ".join(map(numbered.mark, ids))
    return f'<span class="refs">{links}</span>' if links else ""


def short_quote(quote):
    """A long run of `period: value` pairs shows its ends; the ledger and the chart's table hold the rest."""
    pairs = quote.split("; ")
    if len(pairs) <= 6 or not all(re.match(r"[\w-]+: \S", p) for p in pairs):
        return quote
    return f"{pairs[0]}; … {pairs[-1]} ({len(pairs)} values in the ledger)"


def locations(found):
    found = list(dict.fromkeys(found))
    return "; ".join(found) if len(found) <= 8 else f"{len(found)} rows, from {found[0]} to {found[-1]}"


def margin(doc, claim_ids, numbered, *, quotes=True):
    """Margin notes: each distinct passage once, and why any claim is less than supported.

    Without quotes, one note per source lists where in it the values were read.
    """
    notes, places = [], {}
    for cid in claim_ids:
        claim = doc.claims[cid]
        for row in claim["evidence"]:
            sid = row["source_id"]
            if not quotes:
                places.setdefault(sid, []).append(row["locator"])
                continue
            quote = escape(short_quote(row.get("excerpt") or row.get("value")))
            notes.append(f'<p>{numbered.mark(sid)} <b>{escape(row["locator"])}</b> {quote}</p>')
        if claim["status"] != "supported":
            notes.append(f'<p><i>{claim["status"].capitalize()}.</i> {escape(claim["note"])}</p>')
    where = [f'<p>{numbered.mark(sid)} {escape(locations(found))}</p>' for sid, found in places.items()]
    notes = "".join(dict.fromkeys(where + notes))
    return f'<aside class="sidenote" aria-label="Evidence notes">{notes}</aside>' if notes else ""


def plate(doc, chart, label, numbered):
    """A chart with its sources in the margin; the numbers stay in the chart's own table."""
    drawing = charts.figure(chart, label, refs(source_ids(doc, chart.claim_ids), numbered))
    return f'<div class="plate">{drawing}{margin(doc, chart.claim_ids, numbered, quotes=False)}</div>'


def section(doc, part, n, numbered, pics=None):
    figures = [c.id for c in doc.figures]
    links = refs(source_ids(doc, part.claim_ids), numbered)
    prose = "".join(f"<p>{rich(p)}{links if i == len(part.paragraphs) else ''}</p>"
                    for i, p in enumerate(part.paragraphs, start=1))
    copy = f'<div class="result-copy"><h2 id="part-{n}">{escape(part.heading)}</h2>{prose}</div>'
    drawn = "".join(plate(doc, c, f"Figure {figures.index(c.id) + 1}. ", numbered)
                    for c in part.charts if c.id != doc.data.get("lead"))
    return (f'<section class="part" aria-labelledby="part-{n}">{pictures.section_html(pics, part.heading)}<div class="result">{copy}'
            f"{margin(doc, part.claim_ids, numbered)}</div>{drawn}</section>")


def shortlist_section(sl, articles, numbered):
    """Candidates, preceded by one chart per numeric limit when at least two values are verified."""
    drawn = [c for c in (charts.from_criterion(sl, key) for key in sl.criteria) if c]
    plates = "".join(f'<div class="plate">{charts.figure(c, "", refs(source_ids(sl, c.claim_ids), numbered))}</div>' for c in drawn)
    return ('<section class="shortlist" aria-labelledby="shortlist"><h2 id="shortlist">Shortlist</h2>'
            f"{plates}{articles}</section>")


def article(sl, standing, numbered, *, sidenotes):
    cand = standing.candidate
    parts = [f"{rule['title']}: {show(standing.values.get(key), rule) if key not in standing.unknown else 'Unverified'}"
             for key, rule in sl.criteria.items()]
    reasons = [f"Outside the limit for {sl.criteria[k]['title'].lower()} ({limit_text(sl.criteria[k])})." for k in standing.failed]
    body = " ".join(filter(None, (*reasons, cand.get("note", ""))))
    links = refs(sl.source_ids(standing), numbered)
    content = (
        f'<p class="status">{STATES[standing.status]}</p>'
        f'<h3>{escape(cand["name"])}</h3>'
        f'<p class="metric">{escape(" · ".join(parts))}</p>'
        f"<p>{escape(body)}{links}</p>"
    )
    if not sidenotes:
        return f'<article class="result" id="{cand["id"]}">{content}</article>'
    aside = margin(sl, standing.claim_ids, numbered)
    return f'<article class="result" id="{cand["id"]}"><div class="result-copy">{content}</div>{aside}</article>'

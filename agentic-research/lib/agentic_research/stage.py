"""Build a staged report: a page laid out by hand for its subject, with its evidence tied in.

The writer composes the scenes as an HTML fragment, because the look comes from the subject. This
module adds what must not depend on care: numbered citations from the ledger, the source list, the
full record behind the text, embedded pictures and fonts, and a refusal when a claim doesn't exist.
"""
import re
import sys
from datetime import date
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from string import Template

from . import charts, findings, ledger, pictures, report, shortlist
from .urls import check_url

FONTS = (("Archivo", "font-weight:400 900;font-stretch:62% 125%", "archivo.woff2"),
         ("Newsreader", "font-style:normal;font-weight:400 600", "newsreader.woff2"),
         ("Newsreader", "font-style:italic;font-weight:400 600", "newsreader-italic.woff2"))
SLOT = re.compile(r"\{\{\s*([a-z]+)\s*(?::\s*(.*?))?\s*\}\}", re.S)
STYLE = re.compile(r"<style>(.*?)</style>", re.S | re.I)
MARKS = {"on": "", "other": " other", "open": " open", "unsure": " unsure", "cross": " cross"}
MOST = 400  # marks in one run; more can't be counted by eye
HEAVY = 8_000_000
VOID = {"area", "br", "col", "hr", "img", "input", "source", "track", "wbr"}
BANNED = {"script", "iframe", "object", "embed", "form", "base", "link", "meta", "html", "head", "body", "style", "video", "audio", "source"}


class StageError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise StageError(message)


class Page(HTMLParser):
    """What the fragment holds: its title, its links and pictures, and which parts lack a source."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.open, self.titles, self.images, self.reviews = [], [], [], []
        self.parts, self.figures = [], []  # sections and picture holders still open
        self.feed(text)
        self.close()
        require(not self.open, f"<{self.open[-1] if self.open else ''}> is never closed")

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        require(tag not in BANNED, f"remove <{tag}>; the template adds what the page needs")
        for name, value in attrs.items():
            require(not name.startswith("on"), f"<{tag}>: remove {name}")
            require(name not in ("srcset", "poster"), f"<{tag}>: use src instead of {name}")
        link = attrs.get("href")
        if tag == "a" and link and not link.startswith("#"):
            problem = check_url(link, https_only=True)
            require(problem is None, f"link {link[:60]}: {problem}")
        classes = (attrs.get("class") or "").split()
        if tag == "h1":
            self.titles.append("")
        elif tag == "img":
            require("alt" in attrs, f"{attrs.get('src')}: alt is required; say what the picture shows")
            require(attrs.get("src"), "an <img> has no src")
            self.images.append(attrs["src"])
            if self.figures:
                self.figures[-1]["images"].append(attrs["src"])
            elif attrs["alt"]:
                self.reviews.append(f"{attrs['src']}: no credit; put the picture in a <figure> with a <figcaption>")
        elif tag == "section":
            self.parts.append({"name": attrs.get("id", ""), "text": "", "cited": False, "heading": ""})
        if tag == "figure" or "cover" in classes:
            self.figures.append({"depth": len(self.open), "images": [], "credit": False})
        if self.figures and (tag == "figcaption" or "cap" in classes):
            self.figures[-1]["credit"] = True
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == "p" and tag not in self.open:
            raise StageError("</p> without <p>; a paragraph can't hold a figure, a list or another paragraph")
        require(self.open and self.open[-1] == tag, f"</{tag}> closes <{self.open[-1] if self.open else 'nothing'}>")
        self.open.pop()
        if self.figures and self.figures[-1]["depth"] == len(self.open):
            done = self.figures.pop()
            if done["images"] and not done["credit"]:
                self.reviews.append(f"{done['images'][0]}: no credit; add a <figcaption>, or a .cap in the cover")
        if tag == "section":
            part = self.parts.pop()
            if re.search(r"\d", part["text"]) and not part["cited"]:
                self.reviews.append(f"section {' '.join((part['heading'] or part['name'] or 'without a heading').split())!r} has figures and no source")

    def handle_data(self, data):
        if "h1" in self.open:
            self.titles[-1] += data
        for part in self.parts:
            found = {m.group(1) for m in SLOT.finditer(data)}
            part["cited"] = part["cited"] or bool(found & {"cite", "figure", "sources", "record"})
            part["text"] += SLOT.sub("", data)
            if "h2" in self.open:
                part["heading"] += data


def load(path):
    """Findings, a shortlist or a bare ledger; all three hold claims and sources."""
    data = shortlist.read_json(path)
    if isinstance(data, dict) and "schema_version" in data and "claims" in data:
        warnings = ledger.validate(data)
        return findings.Findings({}, data, *ledger.index(data), [], warnings)
    return report.load(path)


def marks(spec):
    """`12 on, 3 other | what they show` as marks a reader can count."""
    counts, _, label = spec.partition("|")
    require(label.strip(), f"marks {counts.strip()!r}: say what they show after a |")
    out, total = "", 0
    for row in counts.split(","):
        found = re.fullmatch(r"\s*(\d+)(?:\s+([a-z]+))?\s*", row)
        require(found and (found.group(2) or "on") in MARKS, f"marks {row.strip()!r}: write a number and one of {', '.join(MARKS)}")
        total += int(found.group(1))
        require(total <= MOST, f"more than {MOST} marks can't be counted; let one mark stand for more, and say so")
        out += f'<i class="mark{MARKS[found.group(2) or "on"]}"></i>' * int(found.group(1))
    return f'<div class="run" role="img" aria-label="{escape(label.strip(), quote=True)}">{out}</div>'


def record(doc, cited, numbered):
    """Every claim with its status, its caveat and the passages behind it. Those the text doesn't use are folded away."""
    def row(cid):
        claim = doc.claims[cid]
        status, note = claim["status"], claim.get("note")
        passages = "".join(
            f'<li>{numbered.mark(e["source_id"])} <b>{escape(e["locator"])}</b> '
            f'{escape(report.short_quote(e.get("excerpt") or e.get("value")))}</li>' for e in claim["evidence"])
        return (f'<details class="item" id="claim-{escape(cid, quote=True)}" data-kind="{status}"><summary><span class="t">{escape(claim["statement"])}</span>'
                f'<span class="m">{status.capitalize()}</span></summary><div class="rec">'
                + (f"<p>{escape(note)}</p>" if note else "") + (f"<ul>{passages}</ul>" if passages else "") + "</div></details>")

    rest = "".join(row(cid) for cid in doc.claims if cid not in cited)
    return "".join(map(row, cited)) + (
        f'<details class="more"><summary>Also recorded, not used in the text</summary><div>{rest}</div></details>' if rest else "")


def embed(source, base):
    """(data URI, width, height) for a picture beside the page."""
    if source.startswith("data:"):
        return source, None, None
    require(not re.match(r"[a-z][a-z0-9+.-]*:|//|/", source, re.I), f"{source[:60]}: save the picture beside the page and link to it by its relative path")
    path = Path(base) / source
    require(path.is_file(), f"{source} not found")
    size = path.stat().st_size
    require(size <= pictures.LIMIT, f"{source} is {size / 1e6:.1f} MB; shrink it below {pictures.LIMIT / 1e6:.0f} MB")
    raw = path.read_bytes()
    mime, width, height = pictures.measure(raw, source)
    return pictures._uri(mime, raw), width, height


def build(fragment, doc, base=Path(".")):
    """Return (html, review lines)."""
    fragment = re.sub(r"<!--.*?-->", "", fragment, flags=re.S)
    own = "\n".join(STYLE.findall(fragment))
    fragment = STYLE.sub("", fragment)
    require("</style" not in own.lower() and "@import" not in own, "the page's styles can't load other styles")
    page = Page(fragment)
    require(len(page.titles) == 1 and page.titles[0].strip(), "the page needs exactly one <h1>, the question it answers")
    reviews = list(page.reviews)
    if "--mark" not in own:
        reviews.append("no <style> sets --mark; the page still wears the default colour instead of its subject's")

    slots = [(m.group(1), (m.group(2) or "").strip()) for m in SLOT.finditer(fragment)]
    names = [name for name, _ in slots]
    require("sources" in names, "add {{sources}} where the source list goes")
    if "record" not in names:
        reviews.append("no {{record}}; the reader can't open the evidence behind the text")
    drawn = {c.id: c for c in getattr(doc, "figures", [])}
    cited = []
    for name, value in slots:
        if name == "cite":
            ids = [c.strip() for c in value.split(",")]
            for cid in ids:
                require(cid in doc.claims, f"unknown claim {cid!r}")
                require(doc.claims[cid]["evidence"], f"claim {cid!r} has no source to cite; say in the text that it is unverified")
            cited += ids
        elif name == "figure":
            require(value in drawn, f"unknown figure {value!r}; figures come from the charts in findings.json")
            cited += drawn[value].claim_ids
    cited = list(dict.fromkeys(cited))
    require(cited, "the text cites no claim; add {{cite: claim-id}} after what it supports")
    for cid in cited:
        if doc.claims[cid]["status"] != "supported":
            reviews.append(f"claim {cid} is {doc.claims[cid]['status']}; check that the text says so")
    for cid in doc.ledger.get("decision_claim_ids", []):
        if cid not in cited:
            reviews.append(f"the answer rests on claim {cid}, which the page never cites")
    every = [*cited, *(c for c in doc.claims if c not in cited)] if "record" in names else cited
    numbered = report.Citations(report.source_ids(doc, every), doc.sources)

    def fill(match):
        name, value = match.group(1), (match.group(2) or "").strip()
        if name == "cite":
            return report.refs(report.source_ids(doc, [c.strip() for c in value.split(",")]), numbered)
        if name == "figure":
            return charts.figure(drawn[value], "", report.refs(report.source_ids(doc, drawn[value].claim_ids), numbered))
        if name == "marks":
            return marks(unescape(value))
        if name == "record":
            return record(doc, cited, numbered)
        if name == "sources":
            return report.checks_note(report.checks(doc, cited)) + f'<ol class="sources">{report.source_list(doc, numbered)}</ol>'
        if name == "date" and doc.data.get("date"):
            day = date.fromisoformat(doc.data["date"])
            return f"{day.day} {day.strftime('%B %Y')}"
        raise StageError(f"unknown or empty slot {{{{{name}}}}}; use cite, figure, marks, record, sources or date")

    def picture(match):
        tag = match.group(0)
        source = re.search(r"""\ssrc\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)
        require(source, f"put the src in quotes: {tag[:80]}")
        uri, width, height = embed(unescape(source.group(1) or source.group(2)), base)
        size = f' width="{width}" height="{height}"' if width and not re.search(r"\swidth\s*=", tag) else ""
        return tag[:source.start()] + f' src="{uri}"{size}' + tag[source.end():]

    def asset(match):
        source = match.group(2)
        if source.startswith(("data:", "#")):
            return match.group(0)
        if source.endswith(".woff2"):
            path = Path(base) / source
            require(not re.match(r"[a-z]+:|/", source) and path.is_file() and path.stat().st_size <= pictures.LIMIT, f"font {source} not found beside the page")
            return f'url("{pictures._uri("font/woff2", path.read_bytes())}")'
        return f'url("{embed(source, base)[0]}")'

    # Pictures first: a quotation from a source, added after this, can never be taken for a tag or a slot.
    body = SLOT.sub(fill, re.sub(r"<img\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", picture, fragment, flags=re.I))
    own = re.sub(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""", asset, own)
    html = Template((report.TEMPLATES / "stage.html").read_text(encoding="utf-8")).substitute(
        title=escape(" ".join(page.titles[0].split())), fonts=report.fontfaces(FONTS), charts=report.chart_styles(), own=own, body=body.strip())
    if len(html) > HEAVY:
        reviews.append(f"the page is {len(html) / 1e6:.0f} MB; shrink its pictures before sending it")
    return html, reviews + list(doc.warnings)


def cmd_stage(a):
    html, reviews = build(a.page.read_text(encoding="utf-8"), load(a.document), a.page.parent)
    require(a.output.resolve() != a.page.resolve(), "the output would overwrite the page you wrote")
    a.output.write_text(html, encoding="utf-8")
    for line in reviews:
        print(f"review: {line}", file=sys.stderr)
    print(a.output)


def register(sub):
    p = sub.add_parser("stage", help="build a staged report from scenes you wrote, with sources and pictures tied in")
    p.add_argument("page", type=Path, help="the scenes, as an HTML fragment")
    p.add_argument("document", type=Path, help="findings.json, shortlist.json or an evidence ledger")
    p.add_argument("output", type=Path)
    p.set_defaults(fn=cmd_stage)

"""ar run: import deep-research reports as ResearchRun folders, verify their citations, export a ledger.

A run folder (research-runs/R-YYYYMMDD-NN/) holds:
  run.md        type: ResearchRun, provider metadata, counts
  index.md      plain listing (OKF reserves index.md)
  report.md     derived report text (JSON adapters)
  prompt.md     the submitted prompt, or "unknown"
  raw/          immutable report bytes, provider JSON, retrieved source snapshots
  citations.md  one row per cited URL (retrieval status, snapshot, hash)
  claims.md     one row per citation occurrence (claim, quote, quote check, verdict)

The Markdown tables are the canonical records. Only the table between the
<!-- table:... --> markers is rewritten; prose around it is preserved.
A deep-research report is a secondary source: citations are leads until the
original is retrieved and judged. `quote-located` proves the words exist, not
that they support the claim. Agent verdicts stay unverified until a human confirms.
"""
from collections import Counter
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

from . import adequacy, ledger, proposals, quotes, retrieval, sections, structure
from .urls import check_url

PRODUCER = "agentic-research/runs"
MIN_QUOTE_CHARS = quotes.MIN_CHARS  # shorter matched quotes are reported as quote-weak
VERDICTS = ("supports", "partial", "contradicts", "not-found", "off-topic")
CIT_COLS = ["ID", "URL", "Domain", "Occurrences", "Status", "Snapshot", "SHA-256", "Retrieved"]
CLM_COLS = ["ID", "Line", "Claim", "Cites", "Quote", "Quote check", "Verdict", "Judged by", "Note"]
PACE_SECONDS = 6  # stay under 12 requests/minute; tests set 0
SCRAPE_URL = "https://api.firecrawl.dev/v2/scrape"


def fail(msg):
    raise ValueError(msg)


def fm(value):
    """A frontmatter scalar: one JSON-quoted line, so provider metadata cannot add or break keys."""
    return json.dumps(re.sub(r"[\r\n\u2028\u2029]+", " ", str(value)), ensure_ascii=False)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# --- URL and quote handling -------------------------------------------------------


def split_text_fragment(url):
    """Return (url_without_text_fragment, quote_dict_or_None).

    Parses a URL text fragment `#:~:text=[prefix-,]start[,end][,-suffix]`
    (the same idea as a W3C TextQuoteSelector).
    """
    parts = urlsplit(url)
    frag = parts.fragment
    if ":~:text=" not in frag:
        return url, None
    before, _, directive = frag.partition(":~:text=")
    directive = directive.split("&")[0]
    pieces = directive.split(",")
    prefix = suffix = end = None
    if pieces and pieces[0].endswith("-"):
        prefix = unquote(pieces.pop(0)[:-1])
    if pieces and pieces[-1].startswith("-"):
        suffix = unquote(pieces.pop()[1:])
    start = unquote(pieces[0]) if pieces else ""
    if len(pieces) > 1:
        end = unquote(pieces[1])
    if not start and end:  # producers sometimes leave a leading comma unencoded: treat the rest as the quote
        start, end = ("," + end).lstrip(","), None
    clean = urlunsplit(parts._replace(fragment=before))
    quote = {k: v for k, v in {"prefix": prefix, "exact": start, "end": end, "suffix": suffix}.items() if v}
    return clean, quote or None


def quote_label(q):
    if not q:
        return ""
    return q["exact"] + (f" … {q['end']}" if q.get("end") else "")


def norm(text):
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[‘’´`]", "'", text)
    text = re.sub(r"[“”]", '"', text)
    text = re.sub(r"[‐-―−]", "-", text)
    text = re.sub(r"[*_`#>\[\]]", "", text)  # Markdown emphasis and link syntax in snapshots
    return re.sub(r"\s+", " ", text).strip()


# --- Markdown tables ----------------------------------------------------------------


def esc(cell):
    return " ".join(str(cell if cell is not None else "").splitlines()).replace("|", "\\|").strip()


def render_table(cols, rows):
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(esc(r.get(c, "")) for c in cols) + " |" for r in rows]
    return "\n".join(lines)


def parse_table(text, name, cols):
    m = re.search(rf"<!-- table:{name} -->\n(.*?)\n<!-- /table:{name} -->", text, re.S)
    if not m:
        fail(f"table:{name} markers not found")
    rows = []
    for line in m.group(1).splitlines()[2:]:
        cells = [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        rows.append(dict(zip(cols, cells)))
    return rows


def write_table(path, name, cols, rows):
    text = read(path)
    block = f"<!-- table:{name} -->\n{render_table(cols, rows)}\n<!-- /table:{name} -->"
    text = re.sub(rf"<!-- table:{name} -->\n.*?\n<!-- /table:{name} -->", lambda _: block, text, flags=re.S)
    retrieval._write(Path(path), text)


# --- Adapters ---------------------------------------------------------------------

URL_PATTERN = r"https?://(?:[^()\s]|\([^()\s]*\))+"  # one level of balanced parentheses: .../Python_(language)
LINK = re.compile(rf"(?<!!)\[([^\]]*)\]\(({URL_PATTERN})\)")
PAREN_LINK = re.compile(rf"\(\s*{LINK.pattern}\s*\)")
MARKER_LABEL = re.compile(r"^\s*(?:\d+|source|link|ref|citation)\s*$", re.I)
# Match the entire aside so sentence attribution starts at '[' and the
# closing bracket never becomes part of a URL. Keep the optional locator.
# Allow one balanced pair at a time inside a URL (IPv6, query arrays,
# parenthesized titles). The outer brackets belong to the citation.
ASIDE_URL = r"https?://(?:[^()\s\[\]]|\([^()\s\[\]]*\)|\[[^\s\[\]]*\])+"
SOURCE_ASIDE = re.compile(
    r"(?<![!\\])\[source:\s*(?P<source>https?://(?:[^()\s\[\]]|\([^()\s\[\]]*\))+)"
    r"(?:\s+\((?P<locator>[^()\[\]\n]+)\))?\s*\](?!\()"
    rf"|(?<![^\s(])\[(?P<bracketed>{ASIDE_URL})\](?=$|[\s.,;!?)])", re.I)
YEAR_LABEL = re.compile(r"[12]\d{3}")
YEAR_CONTEXT = re.compile(r"\b(?:is|was|in|from|until|since|dated|year)\s+$", re.I)
LIST_URL = re.compile(r"^\s*\d+\.\s+<?(https?://\S+?)>?\s*$")
BARE_URL = re.compile(URL_PATTERN)
URL_ASIDE = re.compile(r"(?<!\])\(\s*https?://[^)]*\)")  # "(https://…, Author, 2026)": the bare-URL citation style of chat reports
QUOTED = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')
SENTENCE_END = re.compile(r'(?<=[.!?])["”’)]*\s+(?=[*\["“(A-Z0-9])')
CLAIM_MAX = 400
TABLE_RULE = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$")


def table_cells(line):
    """Cells of a Markdown table row ("| a | b |", or "a | b | c" as pasted from a page), else None."""
    s = line.strip()
    if not (s.startswith("|") or s.count(" | ") >= 2):
        return None
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def strip_links(line):
    return re.sub(LINK, lambda m: m.group(1), line).strip(" -*\t")


def claim_text(line):
    """Sentence for a line with links: parenthesised citations vanish, in-sentence link labels stay."""
    def visible_label(match):
        label = match[1]
        if YEAR_LABEL.fullmatch(label) and YEAR_CONTEXT.search(match.string[:match.start()]):
            return label
        return "" if MARKER_LABEL.match(label) else label

    line = SOURCE_ASIDE.sub("", line)
    line = PAREN_LINK.sub("", line)
    line = LINK.sub(visible_label, line)
    line = re.sub(r"(?<!\w)\(\s*\)", "", line.replace("**", ""))
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s{2,}", " ", line)).strip(" -*\t()")


def safe_url(url):
    """Percent-encode what the URL policy rejects in path and query (parentheses, whitespace)."""
    parts = urlsplit(url)
    fix = lambda part: re.sub(r"[()\s]", lambda m: "%{:02X}".format(ord(m.group(0))), part)
    return urlunsplit(parts._replace(path=fix(parts.path), query=fix(parts.query)))


def sentences(line):
    """(start, end) spans of the sentences in one line. A link that opens a sentence belongs to the one before it."""
    spans, start = [], 0
    for m in SENTENCE_END.finditer(line):
        if line[max(0, m.start() - 6):m.start()].lower() == "et al.":
            continue
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(line)))
    return spans


def line_citations(line):
    """[(start, end, url, label, fragment_quote)] for markdown links and bare URLs, in order of appearance."""
    found, taken = [], []
    for m in LINK.finditer(line):
        clean, quote = split_text_fragment(m.group(2))
        found.append((m.start(), m.end(), clean, m.group(1), quote))
        taken.append((m.start(), m.end()))
    for m in SOURCE_ASIDE.finditer(line):
        if any(a <= m.start() < b for a, b in taken):
            continue
        clean, quote = split_text_fragment(m["bracketed"] or m["source"].rstrip(".,;:"))
        found.append((m.start(), m.end(), clean, m["locator"] or "", quote))
        taken.append(m.span())
    last_close = line.rfind("]")
    for m in BARE_URL.finditer(line):
        if any(a <= m.start() < b for a, b in taken):
            continue
        # Do not reinterpret a rejected bracket label (image, escape,
        # reference definition or adjacent text) as a bare destination.
        if m.start() and line[m.start() - 1] == "[" and m.start() < last_close:
            continue
        url = m.group(0).rstrip(".,;:")
        clean, quote = split_text_fragment(url)
        found.append((m.start(), m.start() + len(url), clean, "", quote))
    return sorted(found)


def prose_quote(sentence, lo, hi):
    """The last quotation of at least MIN_QUOTE_CHARS that sits between the previous citation and this one."""
    best = None
    for m in QUOTED.finditer(sentence):
        if m.start() >= lo and m.end() <= hi:
            q = (m.group(1) or m.group(2)).strip()
            if len(norm(q)) >= MIN_QUOTE_CHARS:
                best = q
    return {"exact": best} if best else None


def clip(text, n=CLAIM_MAX):
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def adapt_markdown(text, surface=""):
    """Each link or bare URL becomes an occurrence whose claim is its sentence. Its quote is the URL text fragment
    or, failing that, the last quotation between the previous citation in the sentence and this one. A bare URL
    and a marker link to the same page in one sentence count once. A numbered URL list counts as consulted (not
    cited) when it sits under a heading containing "consulted", or under "Sources" in deep-research-skill output,
    whose list has always been every URL from the web-search steps. Any other numbered URL list adds list-only
    citations."""
    meta, occurrences, listed, consulted, heading = {}, [], [], [], ""
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            heading = line.lower()
        m = re.match(r"^\*?(Model|Research conducted on):\s*(.+?)\*?\s*$", line.strip())
        if m:
            meta["model" if m.group(1) == "Model" else "submitted"] = m.group(2).strip(" *")
        lm = LIST_URL.match(line)
        if lm:
            is_consulted = "consulted" in heading or (surface == "deep-research-skill" and "sources" in heading)
            (consulted if is_consulted else listed).append(lm.group(1))
            continue
        cells = table_cells(line)
        if cells is not None and TABLE_RULE.match(line.strip()):
            continue
        for segment, lead in ([(cells[0], "")] + [(c, cells[0]) for c in cells[1:]] if cells else [(line, "")]):
            occurrences.extend(segment_occurrences(segment, n, strip_links(lead)))
    return meta, occurrences, listed, {"consulted": [{"url": u} for u in consulted]} if consulted else None


def segment_occurrences(line, n, lead=""):
    """Occurrences in one line or table cell; `lead` (a table row's first cell) prefixes the claim."""
    out = []
    cites = line_citations(line)
    if not cites:
        return out
    spans = sentences(line)
    groups = {}
    for c in cites:
        k = next(i for i, (a, b) in enumerate(spans) if a <= c[0] <= b or i == len(spans) - 1)
        prefix = line[spans[k][0]:c[0]].strip()
        aside = SOURCE_ASIDE.match(line, c[0])
        if aside:
            prefix = SOURCE_ASIDE.sub("", prefix).strip()
        if not k and not prefix and aside:
            # A leading source note has no preceding claim in this cell.
            out.append(dict(line=n, claim="", url=safe_url(c[2]), label=c[3], quote=c[4]))
            continue
        if k and not prefix:  # the sentence starts with this citation
            k -= 1
        groups.setdefault(k, []).append(c)
    for k, group in sorted(groups.items()):
        a, b = spans[k][0], max(spans[k][1], max(c[1] for c in group))
        sentence = line[a:b]
        claim = claim_text(URL_ASIDE.sub("", sentence))
        seen, prev_end = {}, 0
        for start, end, url, label, quote in group:
            lo, hi = prev_end, start - a
            prev_end = end - a
            quote = quote or prose_quote(sentence, lo, hi)
            key = safe_url(url)
            if key in seen:  # bare URL plus marker for one page: keep one, with whichever found the quote
                if quote and not seen[key]["quote"]:
                    seen[key]["quote"] = quote
                continue
            seen[key] = {"line": n, "claim": f"{lead}: {claim}" if lead and claim else (claim or lead),
                         "url": key, "quote": quote, "label": label}
            out.append(seen[key])
    return out


def adapt_openai_json(data):
    """OpenAI Responses API output: url_citation annotations plus web_search_call steps."""
    meta, occurrences, consulted, report = {"model": data.get("model")}, [], [], []
    if data.get("created_at"):
        meta["submitted"] = datetime.datetime.fromtimestamp(data["created_at"]).astimezone().isoformat(timespec="seconds")
    for item in data.get("output", []):
        if item.get("type") == "web_search_call":
            a = item.get("action") or {}
            consulted.append({"type": a.get("type"), "query": a.get("query") or a.get("queries"), "url": a.get("url"),
                              "sources": [s.get("url") for s in a.get("sources") or [] if s.get("url")]})
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            text = part.get("text", "")
            offset = sum(len(r) + 2 for r in report)
            report.append(text)
            for ann in part.get("annotations", []):
                if ann.get("type", "url_citation") != "url_citation":
                    continue
                s, e = ann.get("start_index", 0), ann.get("end_index", 0)
                # Expand the cited span to its sentence for a readable claim.
                ls = max(text.rfind(". ", 0, s), text.rfind("\n", 0, s)) + 1
                le = min([i for i in (text.find(". ", max(e - 1, s)), text.find("\n", e)) if i != -1] or [len(text)])
                clean, quote = split_text_fragment(ann.get("url", ""))
                occurrences.append({
                    "line": f"chars {offset + s}-{offset + e}",
                    "claim": strip_links(text[ls:le + 1]),
                    "url": safe_url(clean), "quote": quote, "label": ann.get("title", ""),
                })
    return meta, occurrences, [], {"consulted": consulted, "report": "\n\n".join(report)}


# Only use explicit references in the answer. Search-result order is never a bibliography.
REFERENCE = re.compile(r"^\s*\[(\d+)\]:?\s+<?(https?://[^\s<>]+)>?\s*$")
MARKERS = re.compile(r"(?<![!\\])\[(\d+(?:\s*,\s*\d+)*)\](?![(:])")
SOURCE_ROW = re.compile(r"^\s*(?:[-*+]\s+)?[*_]*sources?[*_]*:[*_]*\s*", re.I)


BIB_ITEM = re.compile(r"^\s*(?:(\d+)[.)]|[-*+])\s+(?=\[|https?://|<https?://)")
NAMED = re.compile(r"(?<![!\\])\[([^\[\]\n]+)\](?![(:])")
DOI = re.compile(r"(?<![\w/])10\.\d{4,9}/[-._;()/:a-z0-9]+", re.I)
FAILED_TARGET = re.compile(
    r"\b(?:404|not (?:found|accessible|available)|unreachable|unavailable|inaccessible|"
    r"does not (?:resolve|exist)|failed (?:to (?:open|fetch|retrieve)|retrieval)|could not (?:access|retrieve))\b", re.I)
TARGET_LABEL = re.compile(r"\b(?:requested|supplied|provided|target) (?:url|resource|issue|link|page|repository)\b", re.I)


def reference_key(label):
    label = re.sub(r"\s+", " ", label.strip()).casefold()
    return re.sub(r"\s*\(((?:19|20)\d\d[a-z]?)\)$", r", \1", label)


def document_aliases(label, url):
    """Allow a short title only if the host and terminal path corroborate it."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    publisher = host.partition(".")[0]
    path = parts.path.casefold().strip("/").split("/")
    page = path[-1].replace("-", " ").replace("_", " ")
    if not publisher or not page:
        return
    prefix, _, title = reference_key(label).partition(" ")
    if prefix not in (publisher, host):
        return
    if title == page or title.startswith(page + " and "):
        if title != page or prefix != publisher:
            yield publisher + " " + page
        if "docs" in path[:-1]:
            yield publisher + " " + page + " docs"


def reference_lines(text):
    """Index explicit labels and keep bibliography entries out of sentence parsing."""
    lines, definitions, listed, aliases = [], {}, [], set()
    for block in structure.blocks(text):
        n, line = block.line, block.text
        ref = REFERENCE.fullmatch(line)
        item = BIB_ITEM.match(line)
        if block.kind == "body" and not (ref or (item and item[1])):
            lines.append((n, line))
            continue
        entries = [(ref[2], "")] if ref else [(c[2], c[3]) for c in line_citations(line)]
        if not entries:
            entries = [("https://doi.org/" + m[0].rstrip(".,;:)"), "") for m in DOI.finditer(line)]
        number = structure.NUMBER.match(line)
        author = structure.AUTHOR.match(line)
        for url, label in entries:
            clean = safe_url(split_text_fragment(url)[0])
            if block.kind == "unused":
                continue
            if not check_url(clean):
                listed.append(clean)
            if block.kind == "caption" or check_url(clean):
                continue
            keys = []
            if number:
                keys.append(number[1] or number[2])
            if author:
                keys.append(reference_key(f"{author[1]} et al., {author[2]}"))
            if ref:
                keys.append(ref[1])
            if label:
                for alias in document_aliases(label, url):
                    aliases.add(alias)
                    keys.append(alias)
                # Author (2025a), Publisher: Title, or Title (host/path).
                keys.extend([reference_key(label), reference_key(label.split(":")[0]),
                             reference_key(re.sub(r"\s+\([^()\s]+\.[^()\s]+\)$", "", label))])
            keys.append((urlsplit(url).hostname or "").removeprefix("www."))
            for key in filter(None, keys):
                definitions.setdefault(key, set()).add(url)
    return lines, definitions, listed, aliases


MARKUP = re.compile(f"(?P<named>{NAMED.pattern})|(?P<author>{structure.INLINE_AUTHOR.pattern})|(?P<doi>{DOI.pattern})", re.I)


def expand_references(part, definitions, aliases):
    """Expand only unique keys. Leave unmatched and ambiguous labels unresolved."""
    kinds = {}

    def destination(url):
        clean = safe_url(split_text_fragment(url)[0])
        if check_url(clean) or any(c in url for c in "<>\r\n"):
            return None
        return clean

    def resolve(match):
        if MARKERS.fullmatch(match[0]):
            keys = re.split(r"\s*,\s*", match[1])
            kind = "numbered"
        else:
            keys = re.sub(r"^source:\s*", "", match[1], flags=re.I).split(";")
            kind = "named"
        links = []
        for raw in keys:
            key = reference_key(raw)
            targets = definitions.get(key)
            if targets is None and kind == "named":
                # A yearless publisher label may carry a date in the citation.
                if any(k.startswith(key.split(",")[0] + ", ") for k in definitions):
                    continue
                key = re.sub(r", (?:[a-z]+ )?(?:19|20)\d\d(?:-\d\d-\d\d(?: \w+)?)?$", "", key)
                targets = definitions.get(key)
            if targets and len(targets) == 1:
                target = next(iter(targets))
                clean = destination(target)
                if clean:
                    kinds[clean] = "alias" if key in aliases else kind
                    # Expanded references are markers even when the key looks like a year.
                    label = key if kind == "numbered" and not YEAR_LABEL.fullmatch(key) else "ref"
                    links.append(f"[{label}]({safe_url(target)})")
        return " ".join(links) or match[0]

    def doi_link(match):
        token = match[0].rstrip(".,;:")
        while token.endswith(")") and token.count(")") > token.count("("):
            token = token[:-1]
        url = "https://doi.org/" + token
        if not destination(url):
            return match[0]
        kinds[safe_url(url)] = "doi"
        return f"[{token}]({safe_url(url)})" + match[0][len(token):]

    def author_marker(match):
        key = reference_key(f"{match[1]} et al., {match[2]}")
        targets = definitions.get(key, set())
        if len(targets) != 1:
            return match[0]
        dest = next(iter(targets))
        clean = destination(dest)
        if not clean:
            return match[0]
        kinds[clean] = "author-year"
        return f"[{match[0]}]({safe_url(dest)})"

    # Never rewrite identifiers inside existing links or URL paths.
    replacers = {"named": (NAMED, resolve), "author": (structure.INLINE_AUTHOR, author_marker),
                 "doi": (DOI, doi_link)}
    chunks, cursor = [], 0
    for start, end, *_ in line_citations(part) + [(len(part), len(part))]:
        chunk = part[cursor:start]
        # Never pass a generated Markdown destination through another recognizer.
        pos = 0
        for match in MARKUP.finditer(chunk):
            chunks.append(chunk[pos:match.start()])
            pattern, replace = replacers[match.lastgroup]
            chunks.append(replace(pattern.fullmatch(match[0])))
            pos = match.end()
        chunks.append(chunk[pos:])
        chunks.append(part[start:end])
        cursor = end
    return "".join(chunks), kinds


def recover_references(text):
    """Recover review leads only when no usable provider spans exist."""
    lines, definitions, listed, aliases = reference_lines(text)
    occurrences, parent = [], None
    headers = previous = None
    for n, line in lines:
        current = table_cells(line)
        if current and TABLE_RULE.match(line.strip()):
            headers = previous
            continue
        if not current:
            headers = None
        previous = current
        if not line.startswith((" ", "\t")) or not line.strip():
            parent = None
        if SOURCE_ROW.match(line):
            for _, _, url, label, quote in line_citations(line):
                clean = safe_url(url)
                if check_url(clean):
                    continue
                if parent and line.startswith((" ", "\t")):
                    occurrences.append(dict(line=f"section {parent[0]}, sources {n}", claim=parent[1],
                                            url=clean, quote=quote, label=label))
                else:
                    listed.append(clean)
            continue
        bullet = re.match(r"^[-*+]\s+(.+)", line)
        if bullet and not line_citations(bullet[1]):
            parent = n, claim_text(bullet[1])
        topic = re.match(r"^[-*+]\s+\*\*([^*]+?)\*\*:?\s+", line)
        if topic:
            line = line[topic.end():]
        cells = table_cells(line)
        parts = cells or [line]
        for j, part in ((j, span) for j, cell in enumerate(parts) for span in structure.clauses(cell)):
            expanded, kinds = expand_references(part, definitions, aliases)
            lead = claim_text(cells[0]) if j else (topic[1].rstrip(":") if topic else "")
            if j and headers and len(headers) == len(cells):
                lead = claim_text(headers[j]) + " / " + lead
            # A bare identifier, like a bare URL, is a lead without a claim.
            expanded = expanded.lstrip("> ")
            remainder = BARE_URL.sub("", LINK.sub("", expanded)).strip(" .,*:-")
            for row in segment_occurrences(expanded, n, lead):
                if check_url(row["url"]):
                    continue
                if not row["claim"] or not remainder or remainder.casefold() == "doi":
                    listed.append(row["url"])
                    continue
                kind = kinds.get(row["url"], "inline")
                row["line"] = f"{kind} {n}"
                occurrences.append(row)
    used = {o["url"] for o in occurrences}
    return occurrences, [url for url in dict.fromkeys(listed) if url not in used]


def adapt_openrouter_json(data, prompt=""):
    """Normalize completed Responses payloads without assigning ungrounded citations."""
    if not isinstance(data, dict) or data.get("status") != "completed" or data.get("error"):
        raise ValueError("expected a completed OpenRouter response")
    if not isinstance(data.get("output"), list):
        raise ValueError("expected OpenRouter Responses API output")
    try:
        return _normalize_openrouter(data, prompt)
    except (AttributeError, TypeError, OverflowError, OSError) as exc:
        raise ValueError("malformed OpenRouter response") from exc


def _normalize_openrouter(data, prompt):
    listed, consulted, output = [], [], []
    for item in data["output"]:
        if not isinstance(item, dict):
            raise ValueError("invalid OpenRouter output item")
        if item.get("type") == "web_search_call":
            output.append(item)
        if item.get("type") != "message":
            continue
        parts = []
        for part in item.get("content") or []:
            if part.get("type") != "output_text":
                continue
            text = part.get("text")
            if not isinstance(text, str):
                raise ValueError("invalid OpenRouter output text")
            cited = []
            for ann in part.get("annotations") or []:
                if ann.get("type") != "url_citation":
                    continue
                url = ann.get("url")
                if not isinstance(url, str) or not url.strip():
                    raise ValueError("missing OpenRouter citation URL")
                start, end = ann.get("start_index"), ann.get("end_index")
                if ann.get("uncited"):
                    consulted.append({"url": url})
                elif type(start) is int and type(end) is int and 0 <= start < end <= len(text):
                    cited.append(ann)
                else:
                    clean = safe_url(split_text_fragment(url)[0])
                    if clean not in listed:
                        listed.append(clean)
            parts.append(dict(text=text, annotations=cited))
        output.append(dict(type="message", content=parts))
    meta, occ, _, extra = adapt_openai_json(dict(data, output=output))
    if not extra["report"].strip():
        raise ValueError("OpenRouter response contains no report text")
    activity = extra["consulted"] + consulted
    if any(not isinstance(url, str) for url in consulted_urls(activity)):
        raise ValueError("invalid consulted URL")
    extra["consulted"] = activity or None
    if occ:
        for row in occ:
            row["line"] = "provider " + row["line"]
    else:
        occ, other = recover_references(extra["report"])
        listed = list(dict.fromkeys(listed + other))
    # A lookup target can be reopened, but cannot prove its own failed retrieval.
    targets = {safe_url(c[2]) for c in line_citations(prompt)}
    for line in extra["report"].splitlines():
        # Only the URL following the target label is the lookup subject.
        label = TARGET_LABEL.search(line)
        if label:
            tail = line[label.end():]
            for start, _, url, _, _ in line_citations(tail):
                if not tail[:start].strip(" :*(<`"):
                    targets.add(safe_url(url))
                break
    kept = []
    for row in occ:
        if row["url"] in targets and FAILED_TARGET.search(row["claim"]):
            listed.append(row["url"])
        else:
            kept.append(row)
    occ = kept
    listed = list(dict.fromkeys(listed))
    if not occ:
        print("Warning: no usable citation spans. Check the original report before judging claims.", file=sys.stderr)
    return meta, occ, listed, extra


JSON_ADAPTERS = {"structured-json": proposals.adapt, "openai-json": adapt_openai_json, "openrouter-json": adapt_openrouter_json}


# --- Commands -----------------------------------------------------------------------


def consulted_urls(consulted):
    """Unique URLs from step logs (search sources and opened pages) or report lists."""
    urls = []
    for c in consulted or []:
        urls += c.get("sources") or []
        if c.get("url"):
            urls.append(c["url"])
    return list(dict.fromkeys(urls))


def next_run_id(vault):
    base = os.path.join(vault, "research-runs")
    os.makedirs(base, exist_ok=True)
    day = datetime.date.today().strftime("%Y%m%d")
    pattern = re.compile(rf"(?:R-{day}-(\d+)|\.R-{day}-(\d+)\.partial)")
    suffixes = (int(m[1] or m[2]) for name in os.listdir(base) if (m := pattern.fullmatch(name)))
    n = 1 + max(suffixes, default=0)
    return f"R-{day}-{n:02d}", base


def cmd_import(a):
    if not os.path.isdir(a.vault):
        fail(f"vault not found: {a.vault}")
    while True:
        run_id, base = next_run_id(a.vault)
        final = os.path.join(base, run_id)
        reservation = os.path.join(base, f".{run_id}.partial")
        try:
            os.mkdir(reservation)
        except FileExistsError:
            continue
        try:
            # A competing writer may have published between listing and mkdir.
            if os.path.lexists(final):
                continue
            with tempfile.TemporaryDirectory(dir=reservation) as stage:
                run = os.path.join(stage, run_id)
                _populate_run(a, run_id, run)
                if os.path.lexists(final):
                    continue
                os.rename(run, final)
            break
        finally:
            os.rmdir(reservation)
    print(final)


def _populate_run(a, run_id, run):
    raw = os.path.join(run, "raw")
    os.makedirs(os.path.join(raw, "sources"))

    ext = ".json.raw" if a.adapter in JSON_ADAPTERS else ".md.raw"
    raw_report = os.path.join(raw, f"report{ext}")
    shutil.copyfile(a.source, raw_report)  # exact original bytes
    content = read(raw_report)
    if a.adapter in JSON_ADAPTERS:
        options = {"prompt": read(a.prompt)} if a.adapter == "openrouter-json" and a.prompt else {}
        meta, occ, listed, extra = JSON_ADAPTERS[a.adapter](
            json.loads(content, object_pairs_hook=proposals.unique_fields if a.adapter == "structured-json" else None),
            **options)
        if a.adapter == "openrouter-json" and a.provider == "unknown":
            a.provider = "openrouter"
        derived_report = extra["report"]  # written as report.md below; the JSON stays canonical
        consulted = extra["consulted"]
    else:
        meta, occ, listed, extra = adapt_markdown(content, a.surface)
        consulted, derived_report = (extra or {}).get("consulted"), None

    urls = []
    for o in occ:
        if o["url"] not in urls:
            urls.append(o["url"])
    list_only = [u for u in (safe_url(split_text_fragment(x)[0]) for x in listed) if u not in urls]
    urls += list_only
    if a.adapter == "markdown" and not urls and len(content.split()) > 300:
        print("Warning: this long report has no citations. Its export probably lost links. "
              "Re-export as Markdown with links and import again. For Gemini use Docs → Download → Markdown.",
              file=sys.stderr)
    cid = {u: f"C-{i:03d}" for i, u in enumerate(urls, 1)}
    counts = {u: sum(1 for o in occ if o["url"] == u) for u in urls}
    cit_rows = [{"ID": cid[u], "URL": u, "Domain": urlsplit(u).netloc, "Occurrences": counts[u] or "list only",
                 "Status": "unresolved"} for u in urls]
    # Capture once, before clipping. Never overwrite manual edits during locate.
    counts_by_claim = Counter((o["line"], o["claim"]) for o in occ)
    for o in occ:
        if not o["quote"] and counts_by_claim[o["line"], o["claim"]] == 1:
            excerpt = quotes.single_excerpt(o["claim"])
            if excerpt:
                o["quote"] = {"exact": excerpt}
    clm_rows = [{"ID": f"O-{i:03d}", "Line": o["line"], "Claim": clip(o["claim"]), "Cites": cid[o["url"]],
                 "Quote": quote_label(o["quote"]), "Quote check": "not-checked" if o["quote"] else "no-quote",
                 "Verdict": "unjudged"} for i, o in enumerate(occ, 1)]
    # The display label alone cannot distinguish a literal ellipsis from a
    # two-ended URL text fragment. Preserve the selector for that case.
    selectors = {r["ID"]: o["quote"] for r, o in zip(clm_rows, occ) if " … " in r["Quote"]}
    if selectors:
        Path(raw, "quote-selectors.json").write_text(json.dumps(selectors), encoding="utf-8")
    if a.adapter in ("openrouter-json", "structured-json") and occ:
        with open(os.path.join(raw, "citation-origins.json"), "w", encoding="utf-8") as f:
            json.dump({row["ID"]: {"origin": row["Line"].split()[0], "location": row["Line"],
                                    "url": o["url"]} for row, o in zip(clm_rows, occ)}, f, indent=2)
    if consulted is not None:
        with open(os.path.join(raw, "consulted.json"), "w", encoding="utf-8") as f:
            json.dump(consulted, f, indent=1)

    prompt_text, prompt_sha = "unknown", ""
    if a.prompt:
        shutil.copyfile(a.prompt, os.path.join(raw, "prompt.txt.raw"))
        prompt_text = read(a.prompt)
        prompt_sha = sha256(a.prompt)

    gen = f"generated:\n  by: {PRODUCER}\n  at: '{now()}'"
    with open(os.path.join(run, "run.md"), "w", encoding="utf-8") as f:
        f.write(f"""---
type: ResearchRun
title: {fm(f"{run_id} {a.title or os.path.basename(a.source)}")}
description: Deep-research report imported as a run; citations are leads until verified.
status: draft
run_id: {run_id}
provider: {fm(a.provider)}
surface: {fm(a.surface)}
adapter: {fm(a.adapter)}
model: {fm(a.model or meta.get('model') or 'unknown')}
submitted: {fm(a.submitted or meta.get('submitted') or 'unknown')}
claimed_cutoff: {fm(a.cutoff or 'unknown')}
prompt_sha256: {fm(prompt_sha or 'unknown')}
report_snapshot: raw/report{ext}
report_sha256: {sha256(raw_report)}
imported: '{now()}'
consulted_sources: {len(consulted_urls(consulted)) if consulted is not None else 'unknown'}
search_steps: {sum(1 for c in consulted if c.get("type")) if a.adapter == "openai-json" else "unknown"}
cited_sources: {len(urls)}
occurrences: {len(occ)}
{gen}
workflow_status: imported
---

# {run_id}

Imported from `{os.path.basename(a.source)}` with the `{a.adapter}` adapter. A deep-research report is a secondary source: its citations are leads until each original is retrieved and judged (see D-003).

- [Prompt](prompt.md)
{"- [Report text](report.md): derived from the provider JSON" + chr(10) if derived_report else ""}- [Citations](citations.md): one row per cited URL
- [Claims](claims.md): one row per citation occurrence
{"- Consulted (" + ("reported activity" if a.adapter in JSON_ADAPTERS else "list in the report") + "): [raw/consulted.json](raw/consulted.json)" if consulted is not None else "- Consulted sources: unknown. This surface has no step log, so consulted-but-not-cited sources cannot be seen."}

## Status

<!-- status -->
<!-- /status -->
""")
    with open(os.path.join(run, "prompt.md"), "w", encoding="utf-8") as f:
        f.write(f"---\ntype: ResearchPrompt\ntitle: Prompt for {run_id}\nstatus: draft\n{gen}\n---\n\n"
                + ("```text\n" + prompt_text.strip() + "\n```\n" if a.prompt else "Prompt: unknown (not supplied at import).\n"))
    with open(os.path.join(run, "index.md"), "w", encoding="utf-8") as f:  # OKF: plain listing, no frontmatter
        f.write(f"# {run_id}\n\n- [Run record](run.md)\n- [Prompt](prompt.md)\n"
                + ("- [Report text](report.md)\n" if derived_report else "")
                + "- [Citations](citations.md)\n- [Claims](claims.md)\n")
    if derived_report:
        with open(os.path.join(run, "report.md"), "w", encoding="utf-8") as f:
            f.write(f"---\ntype: ResearchReport\ntitle: Report text for {run_id}\nstatus: draft\n"
                    f"description: Text extracted from raw/report{ext}; the raw file is canonical.\n{gen}\n---\n\n{derived_report}\n")
    for name, cols, rows, title, note in [
        ("citations", CIT_COLS, cit_rows, "Citations",
         "One row per cited URL, with any text fragment removed. Status: unresolved → retrieved | retrieval-failed."),
        ("claims", CLM_COLS, clm_rows, "Claims",
         "One row per citation occurrence. Quote check is mechanical; Verdict is a judgment and must name who made it."),
    ]:
        with open(os.path.join(run, f"{name}.md"), "w", encoding="utf-8") as f:
            f.write(f"---\ntype: ResearchRun{title}\ntitle: {title} for {run_id}\nstatus: draft\n{gen}\n---\n\n"
                    f"# {title}\n\n{note}\n\n<!-- table:{name} -->\n{render_table(cols, rows)}\n<!-- /table:{name} -->\n")
    update_status(run)


def run_files(run):
    for name in ("run.md", "citations.md", "claims.md"):
        if not os.path.exists(os.path.join(run, name)):
            fail(f"not a run folder: {run}")
    return os.path.join(run, "citations.md"), os.path.join(run, "claims.md")


def update_status(run):
    cpath, opath = run_files(run)
    cits = parse_table(read(cpath), "citations", CIT_COLS)
    clms = parse_table(read(opath), "claims", CLM_COLS)

    def tally(rows, key):
        out = {}
        for r in rows:
            out[r[key]] = out.get(r[key], 0) + 1
        return ", ".join(f"{k} {v}" for k, v in sorted(out.items())) or "none"
    block = (f"<!-- status -->\n- Citations: {len(cits)} ({tally(cits, 'Status')})\n"
             f"- Occurrences: {len(clms)}\n- Quote check: {tally(clms, 'Quote check')}\n"
             f"- Verdicts: {tally(clms, 'Verdict')}\n- Updated: {now()}\n<!-- /status -->")
    ipath = os.path.join(run, "run.md")
    text = read(ipath)
    text = re.sub(r"<!-- status -->.*?<!-- /status -->", lambda _: block, text, flags=re.S)
    retrieval._write(Path(ipath), text)
    return block


def _snapshot(root, c, check):
    """Validate the saved bytes before any mechanical evidence checks."""
    if c.get("Status") != "retrieved" or not c.get("Snapshot"):
        return None
    try:
        path = (root / c["Snapshot"]).resolve()
        if root not in path.parents:
            check["reason"] = "invalid-snapshot"
            return None
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        check["snapshot_sha256"] = digest
        if not c.get("SHA-256"):
            check["reason"] = "missing-hash"
            return None
        if digest != c["SHA-256"]:
            check["reason"] = "snapshot-changed"
            return None
        page = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        check["reason"] = "unreadable"
        return None
    return path, page


def source_warnings(root, cits, rows):
    by_source = {}
    for row in rows:
        by_source.setdefault(row["Cites"], []).append(row)
    warnings = {}
    for cid, claims in by_source.items():
        citation = cits.get(cid, {})
        saved = _snapshot(root, citation, {})
        if saved is None:
            continue
        for oid, warning in adequacy.assess(saved[1], claims, url=citation["URL"]):
            warnings[oid] = dict(warning, citation=cid, snapshot_sha256=citation["SHA-256"])
    return warnings


def cmd_locate(a):
    cpath, opath = run_files(a.run)
    cits = {r["ID"]: r for r in parse_table(read(cpath), "citations", CIT_COLS)}
    rows = parse_table(read(opath), "claims", CLM_COLS)
    checks = {}
    section_warnings = {}
    root = Path(a.run).resolve()
    selector_file = root / "raw" / "quote-selectors.json"
    try:
        selectors = json.loads(read(selector_file)) if selector_file.is_file() else {}
    except (OSError, ValueError):
        selectors = None
    for r in rows:
        if not r["Quote"]:
            r["Quote check"] = "no-quote"
            if "()" in r["Claim"] and sections.LOCATOR.search(r["Claim"]):
                c = cits.get(r["Cites"], {})
                saved = _snapshot(root, c, {})
                if saved:
                    warning = retrieval.definition_warning(saved[0], c["URL"], saved[1], r["Claim"])
                    if warning:
                        section_warnings[r["ID"]] = dict(warning, citation=r["Cites"], snapshot_sha256=c["SHA-256"])
            continue
        c = cits.get(r["Cites"], {})
        check = dict(status="not-checked", reason="no-snapshot", spans=[])
        checks[r["ID"]] = check
        r["Quote check"] = "not-checked"
        saved = _snapshot(root, c, check)
        if saved is None:
            continue
        path, page = saved
        start = r["Quote"]
        end = None
        if " … " in start:
            if not isinstance(selectors, dict):
                check["reason"] = "invalid-selector"
                continue
            selector = selectors.get(r["ID"])
            if selector is not None:
                if not (isinstance(selector, dict) and isinstance(selector.get("exact"), str)
                        and isinstance(selector.get("end", ""), str)):
                    check["reason"] = "invalid-selector"
                    continue
                if quote_label(selector) == start:
                    start, end = selector["exact"], selector.get("end")
            elif start.count(" … ") == 1 and start not in r["Claim"] and not r["Claim"].endswith("…"):
                # Legacy runs recorded only the range label.
                start, end = start.split(" … ")
        check.update(quotes.verify(page, start, end))
        if check["status"] == "quote-located" and end is None:
            location = sections.locate(page, r["Claim"], c["URL"], start)
            if location.get("reason") == "missing-heading":
                location = retrieval.supplement(path, c["URL"], page, r["Claim"], start) or location
            check["section"] = location
            if location["status"] == "elsewhere":
                check["status"] = "quote-elsewhere"
            if "span" in location and "source" not in location:
                check["spans"] = [location.pop("span")]
        r["Quote check"] = check["status"]
    retrieval._write(root / "section-warnings.json",
        json.dumps(section_warnings, ensure_ascii=False, indent=2) + "\n")
    if section_warnings:
        print("Function definition locations needing review: " + ", ".join(section_warnings))
    warnings = source_warnings(root, cits, rows)
    retrieval._write(root / "source-adequacy.json",
        json.dumps(warnings, ensure_ascii=False, indent=2) + "\n")
    if warnings:
        print("Catalogue citations needing full text: " + ", ".join(warnings))
    retrieval._write(root / "quote-checks.json",
        json.dumps(checks, ensure_ascii=False, indent=2) + "\n")
    write_table(opath, "claims", CLM_COLS, rows)
    print(update_status(a.run))


def cmd_judge(a):
    if a.verdict not in VERDICTS:
        fail(f"verdict must be one of {', '.join(VERDICTS)}")
    if not re.match(r"^(agent|human):\S+$", a.by):
        fail("--by must be agent:<id> or human:<id>")
    _, opath = run_files(a.run)
    rows = parse_table(read(opath), "claims", CLM_COLS)
    target = [r for r in rows if r["ID"] == a.occurrence]
    if not target:
        fail(f"{a.occurrence} not found")
    target[0].update({"Verdict": a.verdict, "Judged by": f"{a.by} {now()[:10]}", "Note": a.note or ""})
    write_table(opath, "claims", CLM_COLS, rows)
    print(update_status(a.run))




# --- Fetch -------------------------------------------------------------------------


def firecrawl_cli_fetch(url, out):
    res = subprocess.run(["firecrawl", "scrape", "-f", "markdown,html", "--json", "--", url],  # `--`: a URL can never act as an option
                         capture_output=True, text=True, timeout=180)
    if res.returncode or not isinstance(res.stdout, str):
        return False
    try:
        data = json.loads(res.stdout)
    except ValueError:
        return False
    if isinstance(data, dict) and "data" in data and "markdown" not in data:
        if data.get("success") is False:
            return False
        data = data["data"]
    return retrieval.save(url, out, data)


def firecrawl_rest_fetch(url, out):
    key = os.environ.get("FIRECRAWL_API_KEY", "")
    req = urllib.request.Request(
        SCRAPE_URL, data=json.dumps({"url": url, "formats": ["markdown", "html"]}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.load(resp)
    except (OSError, ValueError):
        return False
    return (isinstance(data, dict) and data.get("success") is not False
            and retrieval.save(url, out, data.get("data")))


def default_fetcher():
    """A callable (url, out_path) -> bool: the firecrawl CLI if on PATH, else the REST API."""
    if shutil.which("firecrawl"):
        return firecrawl_cli_fetch
    if os.environ.get("FIRECRAWL_API_KEY"):
        return firecrawl_rest_fetch
    fail("no fetcher: install the firecrawl CLI or set FIRECRAWL_API_KEY")


def fetch_run(run, max_n=20, fetcher=None, pace=None):
    cpath, _ = run_files(run)
    fetcher = fetcher or default_fetcher()
    pace = PACE_SECONDS if pace is None else pace
    rows = parse_table(read(cpath), "citations", CIT_COLS)
    todo = [r for r in rows if r["Status"] in ("unresolved", "retrieval-failed")][:max_n]
    print(f"Fetching {len(todo)} of {len(rows)} citations (about 1 credit each)", file=sys.stderr)
    for i, r in enumerate(todo):
        rel = f"raw/sources/{r['ID']}.md.raw"
        out = os.path.join(run, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        problem = check_url(r["URL"])  # never hand an unvalidated string to a fetcher or subprocess
        try:
            ok = False if problem else bool(fetcher(r["URL"], out))
        except (OSError, subprocess.SubprocessError):
            ok = False
        if problem:
            r.update({"Status": "retrieval-failed", "Retrieved": f"{now()} not fetched: {problem}"})
        elif ok and os.path.exists(out) and os.path.getsize(out) > 0:
            r.update({"Status": "retrieved", "Snapshot": rel, "SHA-256": sha256(out), "Retrieved": now()})
        else:
            r.update({"Status": "retrieval-failed", "Retrieved": now()})
        print(f"{r['ID']} {r['Status']}", file=sys.stderr)
        write_table(cpath, "citations", CIT_COLS, rows)  # persist after every call
        if i < len(todo) - 1 and pace:
            time.sleep(pace)
    return update_status(run)


def cmd_fetch(a):
    print(fetch_run(str(a.run), a.max))


# --- Ledger export -----------------------------------------------------------------


def front(text, key):
    m = re.search(rf"^{key}:\s*(.+?)\s*$", text, re.M)
    if not m:
        return ""
    raw = m.group(1)
    try:
        value = json.loads(raw)
        return value if isinstance(value, str) else raw
    except ValueError:
        return raw.strip("\"'")


def judge_by(cell):
    return cell.split()[0] if cell.strip() else ""


def build_ledger(run, question=None):
    run = str(run)
    cpath, opath = run_files(run)
    run_id = front(read(os.path.join(run, "run.md")), "run_id") or os.path.basename(run.rstrip("/"))
    cits = parse_table(read(cpath), "citations", CIT_COLS)
    occs = parse_table(read(opath), "claims", CLM_COLS)
    if not occs:
        fail("run has no citation occurrences")
    today = datetime.date.today().isoformat()
    sources, by_cit, rejected = [], {}, {}
    if len({c["ID"] for c in cits}) != len(cits):
        fail("duplicate citation ID")
    for c in cits:
        try:
            problem = check_url(c["URL"])
        except ValueError:
            problem = "malformed URL"
        if problem:  # isolate it: the sources list keeps only URLs the ledger accepts
            rejected[c["ID"]] = problem
            continue
        status = {"retrieved": "read", "retrieval-failed": "blocked"}.get(c["Status"], "missing")
        sources.append({"id": c["ID"], "url": c["URL"],
                        "checked_on": (c["Retrieved"][:10] if status == "read" and c["Retrieved"] else today),
                        "status": status, "route": "api" if status == "read" else "imported"})
        by_cit[c["ID"]] = sources[-1]

    def quote_warning(o):
        if o["Quote"].strip() and o["Quote check"] != "quote-located":
            return f"Review quotation ({o['Quote check']})."
        return ""

    def evidence(o, position=None):
        row = {"source_id": o["Cites"], "locator": f"{run_id}/{o['ID']} ({o['Quote check']})"}
        if quote_warning(o):
            # Keep the disputed text in the run, never present it as a source excerpt.
            row["value"] = quote_warning(o)
        elif o["Quote"]:
            row["excerpt"] = o["Quote"]
        else:
            snap = next((c["Snapshot"] for c in cits if c["ID"] == o["Cites"]), "")
            row["value"] = f"no quote recorded; judged against snapshot {snap}"
        if position:
            row["position"] = position
        return row

    def conflict_evidence(o):
        row = evidence(o, o["Verdict"])
        reviewer = judge_by(o["Judged by"])
        if reviewer:
            row["reviewed_by"] = reviewer
        if o["Note"].strip():
            row["note"] = o["Note"]
        return row

    def readable(o):
        return by_cit.get(o["Cites"], {}).get("status") == "read"

    def statement(o):
        return o["Claim"] or f"Citation of {o['Cites']}"

    groups = {}
    for o in occs:
        if o["Verdict"] in ("supports", "contradicts") and readable(o):
            groups.setdefault(statement(o), []).append(o)
    merged = {t: g for t, g in groups.items() if {o["Verdict"] for o in g} == {"supports", "contradicts"}}
    # Stable claim identity and evidence order even if the table was reordered.
    for group in merged.values():
        group.sort(key=lambda row: (len(row["ID"]), row["ID"]))
    merged_first = {g[0]["ID"]: g for g in merged.values()}
    merged_ids = {o["ID"] for g in merged.values() for o in g}
    claims = []
    for o in occs:
        if o["ID"] in merged_ids and o["ID"] not in merged_first:
            continue
        v, jnote = o["Verdict"], o["Note"]
        claim = {"id": f"{run_id}-{o['ID']}", "statement": statement(o)}
        if o["ID"] in merged_first:
            g = merged_first[o["ID"]]
            claim.update(status="conflicting", evidence=[conflict_evidence(x) for x in g],
                         note="Cited sources disagree")
            by = None  # Each reviewer judged one occurrence, not the merged claim.
        elif v == "supports" and readable(o):
            warning = quote_warning(o)
            explanation = re.fullmatch(r"(?:locator|rationale):\s*\S.*", jnote.strip(), re.I)
            by = judge_by(o["Judged by"])
            if warning and not (by.startswith("human:") and explanation):
                claim.update(status="unverified", evidence=[],
                             note=f"{warning} Supports verdict needs a human reviewer’s locator or rationale. {jnote}".strip())
            else:
                claim.update(status="supported", evidence=[evidence(o)])
                if warning:
                    claim["evidence"][0]["value"] = jnote
                if jnote:
                    claim["note"] = f"{warning} {jnote}".strip()
        elif v == "contradicts" and readable(o):
            claim.update(status="unverified", evidence=[evidence(o, "contradicts")],
                         note="Cited source contradicts the report" + (f": {jnote}" if jnote else ""))
            by = judge_by(o["Judged by"])
        elif v == "partial" and readable(o):
            claim.update(status="unverified", evidence=[evidence(o)],
                         note="Partial support: " + (jnote or quote_warning(o) or "see evidence"))
            by = judge_by(o["Judged by"])
        else:
            reasons = {"not-found": "Cited source does not contain the claim",
                       "off-topic": "Cited source is off topic for the claim",
                       "unjudged": "Not yet judged against the cited source"}
            reason = reasons.get(v, "Cited source was not retrieved, so the verdict has no evidence")
            if v in ("supports", "contradicts", "partial") and not readable(o):
                reason = f"Verdict {v} recorded but the cited source was not retrieved"
            if o["Cites"] in rejected:
                reason = f"Citation {o['Cites']} rejected by URL policy ({rejected[o['Cites']]})"
            claim.update(status="unverified", evidence=[], note=reason + (f": {jnote}" if jnote else ""))
            by = judge_by(o["Judged by"])
        if by:
            claim["reviewed_by"] = by
        claims.append(claim)
    q = question or front(read(os.path.join(run, "run.md")), "title") or f"Verification of {run_id}"
    data = {"schema_version": 1, "question": q, "sources": sources, "claims": claims, "decision_claim_ids": []}
    # A rejected URL may also be repeated in free text or a reviewer note.
    # Longest first when one rejected link is a prefix of another.
    for citation in sorted(cits, key=lambda c: len(c["URL"]), reverse=True):
        url = citation["URL"]
        if citation["ID"] not in rejected or not url:
            continue
        placeholder = f"[rejected {citation['ID']}]"
        data["question"] = data["question"].replace(url, placeholder)
        for claim in claims:
            for field in ("statement", "note"):
                if field in claim:
                    claim[field] = claim[field].replace(url, placeholder)
            for row in claim["evidence"]:
                for field in ("excerpt", "value", "note"):
                    if field in row and url in row[field]:
                        row[field] = row[field].replace(url, placeholder)
                        if field == "excerpt":
                            row["value"] = row.pop("excerpt")
    ledger.validate(data)
    return data


def cmd_to_ledger(a):
    data = build_ledger(a.run, a.question)
    retrieval._write(Path(a.out), json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(a.out)


def cmd_status(a):
    print(update_status(str(a.run)))


def cmd_report(a):
    from . import catalogue  # the HTML side stays out of the run pipeline's import path
    print(json.dumps(catalogue.build_run(a.run, a.output_html, a.project_dir)))


def register(sub):
    r = sub.add_parser("run", help="import deep-research reports and verify their citations")
    rs = r.add_subparsers(dest="run_cmd", required=True)
    proposals.register(rs)
    i = rs.add_parser("import", help="import a report as a ResearchRun folder")
    i.add_argument("source")
    i.add_argument("--vault", required=True)
    i.add_argument("--adapter", choices=["markdown", *JSON_ADAPTERS], default="markdown")
    i.add_argument("--provider", default="unknown")
    i.add_argument("--surface", default="unknown")
    i.add_argument("--model")
    i.add_argument("--submitted")
    i.add_argument("--cutoff", help="research cutoff the report claims")
    i.add_argument("--prompt", help="file with the exact submitted prompt")
    i.add_argument("--title")
    i.set_defaults(fn=cmd_import)
    f = rs.add_parser("fetch", help="retrieve cited URLs (firecrawl CLI or REST)")
    f.add_argument("run")
    f.add_argument("--max", type=int, default=20)
    f.set_defaults(fn=cmd_fetch)
    l = rs.add_parser("locate", help="mechanical quote check")
    l.add_argument("run")
    l.set_defaults(fn=cmd_locate)
    j = rs.add_parser("judge", help="record an attributed verdict")
    j.add_argument("run")
    j.add_argument("occurrence")
    j.add_argument("verdict")
    j.add_argument("--by", required=True, help="agent:<id> or human:<id>")
    j.add_argument("--note")
    j.set_defaults(fn=cmd_judge)
    s = rs.add_parser("status", help="counts by status")
    s.add_argument("run")
    s.set_defaults(fn=cmd_status)
    t = rs.add_parser("to-ledger", help="write an evidence ledger from a judged run")
    t.add_argument("run")
    t.add_argument("out")
    t.add_argument("--question")
    t.set_defaults(fn=cmd_to_ledger)
    rp = rs.add_parser("report", help="review page: every citation occurrence with its quote check, failures first")
    rp.add_argument("run")
    rp.add_argument("output_html")
    rp.add_argument("--project-dir", help="where the catalogue project is kept (default: next to the page)")
    rp.set_defaults(fn=cmd_report)

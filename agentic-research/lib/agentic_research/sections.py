"""Conservative location checks for exact excerpts in Markdown snapshots."""
import re
from urllib.parse import unquote, urlsplit

from . import quotes

NUMBER = r"\d+(?:\.\d+)*"
CHAPTER = r"\d+|[IVXLCDM]+"
LOCATOR = re.compile(rf"(?:(?:\bsection\s+|§\s*)({NUMBER}|(?-i:[A-Z]))|\bchapter\s+({CHAPTER}))\b", re.I)
BOOK = re.compile(r"\bbook\s+(?:the\s+)?(first|second|third|\d+|[IVXLCDM]+)\b", re.I)
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+)")
RELATIVE = re.compile(r"\b(?:before|after|outside|between)\s+(?:section|chapter|§)", re.I)
RANGE = re.compile(r"\s*(?:[-–—]|to\b|through\b|and\b|,)\s*(?:\d|[IVXLCDM]+\b|[A-Z]\b)", re.I)
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def ordinal(token):
    token = token.upper()
    if token.isdigit():
        return token.lstrip("0") or "0"
    if token in ("FIRST", "SECOND", "THIRD"):
        return str(("FIRST", "SECOND", "THIRD").index(token) + 1)
    if not re.fullmatch(r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})", token):
        return None
    values = [ROMAN[c] for c in token]
    return str(sum(-v if v < following else v for v, following in zip(values, values[1:] + [0])))


def key(match):
    if match[1]:
        return "section " + match[1].upper()
    number = ordinal(match[2])
    return "chapter " + number if number else None


def headings(page):
    """Yield the extent of each heading line. Ignore fenced examples."""
    pos, fence = 0, None
    for line in page.splitlines(keepends=True):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)", line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
        elif marker:
            fence = marker[1]
        elif (h := HEADING.match(line)):
            yield pos, pos + len(line), len(h[1]), h[2].strip()
        pos += len(line)


def locate(page, claim, url, excerpt):
    """Require one target. Only report an outside hit for a bounded target."""
    if not excerpt.strip():
        return dict(status="unknown", reason="empty-excerpt")
    claim = claim.replace(excerpt, "")
    locators = list(LOCATOR.finditer(claim))
    if RELATIVE.search(claim) or any(RANGE.match(claim, m.end()) for m in locators):
        return dict(status="unknown", reason="relative-or-range")
    targets = {key(m) for m in locators}
    books = {ordinal(m[1]) for m in BOOK.finditer(claim)}
    fragment = unquote(urlsplit(url).fragment)
    if fragment:
        anchor = re.fullmatch(rf"section-({NUMBER}|[A-Z])|chap(?:ter)?-?({CHAPTER})", fragment, re.I)
        if not anchor:
            return dict(status="unknown", reason="unsupported-anchor")
        targets.add(key(anchor))
    if len(targets) != 1 or len(books) > 1 or None in targets or None in books:
        return dict(status="unknown", reason="ambiguous-or-missing-locator")
    target = targets.pop()
    book = next(iter(books), None)
    current_book = book_level = toc_level = None
    stack, candidates, hits = [], [], []
    lines = list(headings(page))
    for i, (start, body, level, title) in enumerate(lines):
        b = BOOK.match(title)
        while stack and (b or stack[-1][0] >= level):
            stack.pop()[1]["end"] = start
        # Some books use flat chapter headings. Only explicit chapters may
        # inherit a book across a sibling boundary, never an appendix or TOC.
        locator = LOCATOR.match(title)
        flat_chapter = locator and locator[2]
        if book_level is not None and (level < book_level or (level == book_level and not flat_chapter)):
            current_book = book_level = None
        if toc_level and level <= toc_level:
            toc_level = None
        if title.strip(" #").casefold() in ("contents", "table of contents"):
            toc_level = level
        if toc_level:
            continue
        if b:
            current_book, book_level = ordinal(b[1]), level
        if (m := locator):
            label = None if RANGE.match(title, m.end()) else key(m)
        elif (m := re.match(rf"({NUMBER})[.)]?(?:\s|$)", title)):
            label = None if len(m[1]) == 4 and m[1].isdigit() else "section " + m[1]
        else:
            label = None
        if label:
            node = dict(label=label, start=body, end=None, book=current_book)
            stack.append((level, node))
            if label == target and (not book or current_book == book):
                candidates.append(node)
        if not stack:
            continue
        stop = lines[i + 1][0] if i + 1 < len(lines) else len(page)
        # A fenced example may contain both mock headings and copied text.
        if re.search(r"(?m)^ {0,3}(?:`{3,}|~{3,})", page[body:stop]):
            if quotes._find(page[body:stop], excerpt.strip(), 0):
                return dict(status="unknown", reason="fenced-content")
            continue
        match = quotes._find(page[body:stop], excerpt.strip(), 0)
        if match:
            hits.append((stack[-1][1], dict(start=body + match.start(), end=body + match.end(),
                                             text=match.group())))
    result = dict(status="unknown", target=target)
    if len(candidates) != 1:
        return dict(result, reason="ambiguous-heading" if candidates else "missing-heading")
    section = candidates[0]
    end = section["end"] or len(page)
    for _, span in hits:
        if section["start"] <= span["start"] < end:
            return dict(result, status="in-section", span=span,
                        also_elsewhere=any(not section["start"] <= s["start"] < end for _, s in hits))
    if not section["end"] or not page[section["start"]:end].strip():
        return dict(result, reason="incomplete-section")
    if hits:
        found = {(f"book {h['book']} " if h["book"] else "") + h["label"] for h, _ in hits}
        return dict(result, status="elsewhere", found=sorted(found), span=hits[0][1])
    return dict(result, reason="unscoped-match")

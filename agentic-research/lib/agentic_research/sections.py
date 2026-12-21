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


def body_headings(lines):
    toc_level = None
    for i, (_, _, level, title) in enumerate(lines):
        if toc_level and level <= toc_level:
            toc_level = None
        if title.strip(" #").casefold() in ("contents", "table of contents"):
            toc_level = level
        if toc_level:
            continue
        yield i, lines[i]


def roman_chapters(lines):
    """Infer chapters only from runs of three consecutive titled peers."""
    peers = []
    labels = {}
    if any(BOOK.match(title) for _, _, _, title in lines):
        return labels
    for _, (start, _, level, title) in body_headings(lines):
        match = re.match(r"^([IVXLCDM]+)\.?\s+\S", title)
        number = ordinal(match[1]) if match else None
        if not number or (peers and (peers[-1][1] != level or peers[-1][2] + 1 != int(number))):
            peers.clear()
        if number:
            peers.append((start, level, int(number)))
            if len(peers) >= 3:
                for pos, _, n in peers[-3:]:
                    labels[pos] = f"chapter {n}"
    return labels


def chapter_page(page, lines, url, target, excerpt):
    """A page-level locator conflict says nothing about an uncited page."""
    if len(lines) != 1 or lines[0][2] != 1 or re.search(r"(?m)^ {0,3}(```|~~~)", page):
        return None
    _, body, _, title = lines[0]
    suffix = rf"/chapter\s+({CHAPTER})$"
    heading = re.search(suffix, title, re.I)
    path = re.search(suffix, unquote(urlsplit(url).path).rstrip("/").replace("_", " "), re.I)
    if not heading or not path or not ordinal(heading[1]) or ordinal(heading[1]) != ordinal(path[1]):
        return None
    hit = quotes._find(page, excerpt, 0)
    if not hit or hit.start() < body or quotes._find(page, excerpt, hit.end()):
        return None
    found = "chapter " + ordinal(heading[1])
    return dict(status="in-section" if found == target else "elsewhere", reason="chapter-page",
                target=target, found=[found], span=dict(start=hit.start(), end=hit.end(), text=hit[0]))


FUNCTION_TITLE = re.compile(rf"({NUMBER})\.?\s+([A-Za-z_]\w*)\(\) Function(?: Extension)?$", re.I)


def definition_warning(page, claim, url):
    """Flag conflicting definition headings for review, never infer paraphrase support."""
    locators = list(LOCATOR.finditer(claim))
    names = re.findall(r"\b([A-Za-z_]\w*)\(\)", claim)
    if (len(names) != 1 or len(locators) != 1 or not locators[0][1] or RELATIVE.search(claim)
            or RANGE.match(claim, locators[0].end()) or BOOK.search(claim)):
        return None
    name, target = names[0], locators[0][1]
    subject = rf"(?:the\s+)?{re.escape(name)}\(\)\s+function"
    section = rf"section\s+{re.escape(target)}(?:\s+of\s+RFC\s+\d+)?"
    if not re.match(rf"^(?:in {section},?\s+{subject}|{subject} in {section})\s+"
                    r"(?:requires|does not require|returns|provides|accepts)\b", claim, re.I):
        return None
    fragment = unquote(urlsplit(url).fragment)
    if fragment and fragment not in ("section-" + target, "name-" + name):
        return None
    lines = list(headings(page))
    entries = {}
    definitions = []
    for i, (_, _, _, title) in body_headings(lines):
        if m := re.match(rf"({NUMBER})\.?\s+", title):
            if m[1] in entries:
                return None
            entries[m[1]] = i
        if (m := FUNCTION_TITLE.fullmatch(title)) and m[2] == name:
            definitions.append(m[1])
    if len(definitions) != 1:
        return None
    found = definitions[0]
    # A missing subheading is only actionable inside a bounded sibling definition.
    scope = target if target in entries else target.rpartition(".")[0]
    if (scope not in entries or scope == found or scope.rpartition(".")[0] != found.rpartition(".")[0]):
        return None
    i = entries[scope]
    _, body, level, title = lines[i]
    if not FUNCTION_TITLE.fullmatch(title) or level != lines[entries[found]][2]:
        return None
    end = next((p for p, _, depth, _ in lines[i + 1:] if depth <= level), None)
    if not end or not page[body:end].strip() or re.search(rf"\b{re.escape(name)}\b", page[body:end]):
        return None
    return dict(reason="function-heading-mismatch", target="section " + target,
                found="section " + found, subject=name + "()", scope=title, definition=lines[entries[found]][3])


def locate(page, claim, url, excerpt):
    """Require one target. Only report an outside hit for a bounded target."""
    if not excerpt.strip():
        return dict(status="unknown", reason="empty-excerpt")
    original = claim
    claim = claim.replace(excerpt, "")
    locators = list(LOCATOR.finditer(claim))
    if RELATIVE.search(claim) or any(RANGE.match(claim, m.end()) for m in locators):
        return dict(status="unknown", reason="relative-or-range")
    targets = {key(m) for m in locators}
    books = {ordinal(m[1]) for m in BOOK.finditer(claim)}
    fragment = unquote(urlsplit(url).fragment)
    if fragment:
        anchor = re.fullmatch(rf"section-({NUMBER}|[A-Z])|chap(?:ter)?-?({CHAPTER})", fragment, re.I)
        if fragment.startswith("name-") and len(targets) == 1:
            # Check the explicit number independently. Never validate the named
            # fragment or let it turn a numeric match into affirmative support.
            location = locate(page, original, "", excerpt)
            if location["status"] == "elsewhere":
                for _, (_, _, _, title) in body_headings(list(headings(page))):
                    m = FUNCTION_TITLE.fullmatch(title)
                    if (m and fragment == "name-" + m[2]
                            and re.search(rf"\b{re.escape(m[2])}\(\)", excerpt)
                            and location["found"] == ["section " + m[1]]):
                        return dict(location, fragment="unverified")
            elif location.get("reason") == "missing-heading":
                return dict(location, fragment="unverified")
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
    if target.startswith("chapter ") and not book and not fragment:
        single = chapter_page(page, lines, url, target, excerpt.strip())
        if single:
            return single
    roman = roman_chapters(lines) if target.startswith("chapter ") else {}
    for i, (start, body, level, title) in enumerate(lines):
        b = BOOK.match(title)
        while stack and (b or stack[-1][0] >= level):
            stack.pop()[1]["end"] = start
        # Some books use flat chapter headings. Only explicit chapters may
        # inherit a book across a sibling boundary, never an appendix or TOC.
        locator = LOCATOR.match(title)
        flat_chapter = start in roman or (locator and locator[2])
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
            label = roman.get(start)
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

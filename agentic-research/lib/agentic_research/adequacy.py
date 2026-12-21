"""Conservative source-type warnings. These never decide a claim's truth."""
import re
from urllib.parse import unquote, urlsplit

from . import sections


ACCESS = re.compile(r"\b(?:read online|download (?:for free|html|epub|the book)|borrow this book)\b", re.I)
FORMAT = re.compile(r"\b(?:epub[23]?|kindle|mobi|plain text)\b", re.I)
RECORD = re.compile(r"\b(?:isbn|ebook[- ]no|library of congress|oclc)\b", re.I)
DETAILS = re.compile(r"\b(?:author|publisher|release date|publication date|about this ebook)\b", re.I)
BODY = re.compile(r"\b(?:start of (?:this|the) project gutenberg|chapter\s+(?:[ivxlcdm]+|\d+|one|two))\b", re.I)
METADATA = re.compile(
    r"\b(?:isbn|release date|published|published by|publisher|edition|download|availability|"
    r"table of contents|listed|listing|author|ebook number|copyright|format|metadata)\b", re.I)


def catalogue_signals(page):
    """Require independent access, format and bibliographic cues in the text."""
    # Do not let link destinations supply the cues.
    text = re.sub(r"https?://\S+", " ", page)
    text = " ".join(re.sub(r"[*_|`\[\]]", " ", text).split())
    if BODY.search(text) or any(sections.LOCATOR.match(title) or re.match(r"\d+[.) ]", title)
                                for _, _, _, title in sections.headings(page)):
        return []
    signals = [pattern.search(text) for pattern in (ACCESS, FORMAT, RECORD, DETAILS)]
    return [match[0] for match in signals] if all(signals) else []


INDEX_TITLE = re.compile(r"\b(?:list of chapters|table of contents)\b", re.I)
INDEX_CLAIM = re.compile(
    r"\b(?:titl(?:e|ed)|called|named|index|contents|chapter list|heading|preface|"
    r"introduction|dedication|summary|appears|follows|precedes|link|starts on page)\b", re.I)


# Accept only bounded end matter. A footer marker alone must never hide prose.
END_MATTER = re.compile(
    r"(?:This book is dedicated\b.{0,180}?)?"
    r"This work was published\b[^.]{1,200}\bpublic domain\b[^.]{0,150}\."
    r"(?:\s*Public domain(?:false){0,4}){0,4}"
    r'(?:\s*Retrieved from [" ]*Categories:.{0,1200}\bPrivacy policy\b.{0,240})?$', re.I)


def wikisource_chapters(page, url):
    """Recognize a compact chapter list on an English Wikisource work page."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return {}
    path = unquote(parts.path)
    if (parts.scheme not in ("http", "https") or parts.netloc != "en.wikisource.org"
            or parts.query or parts.fragment or path in ("/wiki/.", "/wiki/..")
            or not re.fullmatch(r"/wiki/[^/:%\\?#]+", path)):
        return {}
    text = re.sub(r"https?://\S+", " ", page)
    text = " ".join(re.sub(r"[*_|\x60\[\]\u200b]", " ", text).split())
    titles = list(INDEX_TITLE.finditer(text))
    if len(titles) != 1 or any(sections.LOCATOR.match(h) or re.match(r"\d+[.) ]", h)
                               for _, _, _, h in sections.headings(page)):
        return {}
    before, listing = text[:titles[0].start()], text[titles[0].end():]
    if len(before) > 4096 or BODY.search(before) or sections.BOOK.search(before):
        return {}
    # Full-text editions often repeat chapter labels after the contents.
    entries = list(sections.LOCATOR.finditer(listing))
    if len(entries) < 3 or listing[:entries[0].start()].strip(" .:-"):
        return {}
    chapters = {}
    for n, match in enumerate(entries, 1):
        if not match[2] or sections.ordinal(match[2]) != str(n):
            return {}
        stop = entries[n].start() if n < len(entries) else len(listing)
        title = listing[match.end():stop]
        if n == len(entries):
            title = END_MATTER.sub("", title)
        if (not title.strip(" .:—-") or len(title) > 100 or
                re.search(r"\b(?:This book is dedicated|This work was published|Retrieved from)\b", title, re.I)):
            return {}
        chapters[str(n)] = title.strip(" .:—-")
    return chapters


def chapter_needed(claim, chapters, quote):
    locators = list(sections.LOCATOR.finditer(claim))
    if (len(locators) != 1 or not locators[0][2]
            or sections.BOOK.search(claim) or sections.RELATIVE.search(claim)
            or sections.RANGE.match(claim, locators[0].end())):
        return False
    locator = locators[0]
    title = chapters.get(sections.ordinal(locator[2]))
    if not title:
        return False
    # Compare only with this entry, never another chapter or the preface.
    detail = claim[locator.end():].strip(" .:—-")
    detail = re.sub(r"^is\s+", "", detail, flags=re.I)
    if not quote and not detail and not claim[:locator.start()].strip():
        return False
    def normalized(text):
        text = text.strip(" .:—–-«»“”\"'").replace("’", "'")
        return " ".join(text.casefold().split())

    return normalized(quote or detail) != normalized(title)


def assess(page, rows, *, url=""):
    """Yield only actionable warnings for claims requiring the work itself."""
    signals = catalogue_signals(page)
    chapters = wikisource_chapters(page, url) if not signals else {}
    if not signals and not chapters:
        return
    for row in rows:
        quote = row["Quote"]
        claim = row["Claim"]
        if quote:
            # Remove the marked passage without consuming identical words in the locator.
            if chapters:
                for left, right in ("«»", "“”", '""', "‘’", "''"):
                    marked = left + quote + right
                    if marked in claim:
                        claim = claim.replace(marked, "", 1)
                        break
                else:
                    if claim.count(quote) > 1:
                        continue
                    claim = claim.replace(quote, "", 1)
            else:
                claim = claim.replace(quote, "")
        if METADATA.search(claim):
            continue
        if chapters and (INDEX_CLAIM.search(claim) or not chapter_needed(claim, chapters, quote)):
            continue
        if quote:
            if row["Quote check"] != "quote-missing":
                continue
        elif not sections.LOCATOR.search(claim):
            continue
        warning = dict(status="catalogue-only", signals=signals,
                       reason="missing-excerpt" if quote else "passage-needed")
        if chapters:
            warning.update(source_type="chapter-index", signals=["Wikisource", f"{len(chapters)} chapter entries"])
        yield row["ID"], warning

"""Conservative source-type warnings. These never decide a claim's truth."""
import re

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


def assess(page, rows):
    """Yield only actionable warnings for claims requiring the work itself."""
    signals = catalogue_signals(page)
    if not signals:
        return
    for row in rows:
        quote = row["Quote"]
        claim = row["Claim"].replace(quote, "") if quote else row["Claim"]
        if METADATA.search(claim):
            continue
        if quote:
            if row["Quote check"] != "quote-missing":
                continue
        elif not sections.LOCATOR.search(claim):
            continue
        yield row["ID"], dict(status="catalogue-only", signals=signals,
                              reason="missing-excerpt" if quote else "passage-needed")

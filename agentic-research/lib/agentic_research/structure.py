"""Line-preserving structural pass for research answers. No provider or network dependencies."""
import re
from dataclasses import dataclass

HEADING = re.compile(r"(?:primary\s+)?(?:sources|references|bibliography|works cited)", re.I)
# Restrict exits to explicit report headings. Publishers and bold titles remain references.
RESUME = re.compile(r"(?:\d+(?:\.\d+)*[.)]?\s+)?(?:findings|results|discussion|conclusions?|recommendations)", re.I)
CAPTION = re.compile(r"(?:cited (?:paper|study|article)|(?:citation|reference) for .+)", re.I)
NUMBER = re.compile(r"^\s*(?:[-*+]\s+)?(?:\[(\d+)\]:?|(\d+)[.)])\s+")
# Only unambiguous source-list headings, e.g. "Versioned Source List" or "Sources and Notes".
# Not "Source Analysis" or "How to reference figures".
LISTING = re.compile(r"(?:\d+[.)]?\s+)?(?:versioned\s+)?(?:source|reference)\s+list"
                     r"|(?:\d+[.)]?\s+)?(?:sources|references)\s+(?:and|&)\s+notes", re.I)
# A numbered entry, "[1] Publisher, Title: https://…", after DECORATED is normalized. Never a link label "[1](…)".
DEFINITION = re.compile(r"^\s*(?:[-*+]\s+)?\[\d+\]:?\s+\S")
# A balanced bold marker, "**[1]**", "**[1]:**", "**[1]**:" or "__2.__", never "**[1]:**:". Rewritten to "[n]".
DECORATED = re.compile(r"^(\s*(?:[-*+]\s+)?)(\*\*|__)(?:\[(\d+)\](?::\2|\2:?)|(\d+)[.)]\2)(?=\s)")
# A standalone labelled source row whose value is one URL or one full Markdown link:
# "Source [LOC-1]: https://…" or "**Source [LOC-1]:** [Title](https://…)". It lists a source; it is not a claim.
LABELLED = re.compile(
    r"\s*(?:[-*+]\s+)?(?:(\*\*|__)sources?\s+\[[^\[\]\n]+\](?::\1|\1:)|sources?\s+\[[^\[\]\n]+\]:)\s+"
    r"(?:<?https?://[^\s<>]+>?|\[[^\[\]\n]*\]\(https?://(?:[^()\s]|\([^()\s]*\))+\))\s*", re.I)
AUTHOR = re.compile(r"^\s*(?:[-*+]\s+)?([\w’'-]+),[^()]{0,100}?\bet al\.\s*\(((?:19|20)\d\d[a-z]?)\)", re.I)
INLINE_AUTHOR = re.compile(r"\(([\w’'-]+)\s+et al\.,?\s+((?:19|20)\d\d[a-z]?)\)", re.I)
SOURCE = re.compile(r"\s*\(sources?:\s*(.+)\)\s*\.?\s*$", re.I)
CLAUSE = re.compile(r"(?<=\])(?:,\s*(?:(?:but|and|while|whereas|yet)\s+)?|;\s+|\s+(?:but|whereas)\s+)", re.I)


@dataclass
class Block:
    line: int
    text: str
    kind: str


def blocks(text):
    """Classify before link extraction. An adjacent source caption belongs to its quotation."""
    result = []
    section, fence, listing = "body", None, False
    lines = text.splitlines()
    for n, raw in enumerate(lines, 1):
        marker = re.match(r"^\s*(`{3,}|~{3,})(.*)$", raw)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            result.append(Block(n, "", "body"))
            continue
        heading = raw.strip(" #*_:")
        inline = re.match(r"^(?:#+\s*|\*\*)(.+?):(?:\*\*)?\s+(.+)$", raw)
        if inline and CAPTION.fullmatch(inline[1]) and re.search(r"https?://", inline[2]):
            result.append(Block(n, inline[2], "caption"))
            section, listing = "body", False
            continue
        bold = re.fullmatch(r"\s*(\*\*|__)[^*_\n]+\1:?\s*", raw)
        if (bold and raw == raw.lstrip() and section in ("references", "unused")
                and RESUME.fullmatch(heading)):
            # An ambiguous title followed by another reference stays in the list.
            j = n
            while j < len(lines) and not lines[j].strip():
                j += 1
            following = lines[j] if j < len(lines) else ""
            if (following and not NUMBER.match(following) and not AUTHOR.match(following)
                    and not DECORATED.match(following) and not following.lstrip().startswith(
                        ("[", "http://", "https://", "**", "__"))):
                section, listing = "body", False
                result.append(Block(n, "", section))
                continue
        if raw.startswith("#") or bold:
            listing = bool(LISTING.fullmatch(heading))
            if listing:
                section = "body"
                result.append(Block(n, "", section))
                continue
        if HEADING.fullmatch(heading):
            section = "references"
        elif heading.casefold() == "further reading":
            section = "unused"
        elif CAPTION.fullmatch(heading) and raw.startswith(("#", "**")):
            section = "caption"
        else:
            if raw.startswith("#"):
                section = "body"
            line = re.sub(r"`([^`]*)`", lambda m: "" if re.search(r"https?://|\[|10\.\d+/", m[1]) else m[1], raw)
            entry = DECORATED.sub(lambda m: f"{m[1]}[{m[3] or m[4]}]", line)
            if section == "references":
                line = entry
            if listing and line.strip() and not DEFINITION.match(entry):
                # Blank lines may separate entries. Resumed prose ends a mixed source list.
                listing = False
            if section == "body" and LABELLED.fullmatch(line):
                # Listed, never indexed as a marker definition, never a claim, never attached to a bullet.
                result.append(Block(n, line, "caption"))
                continue
            if (section == "body" and listing and DEFINITION.match(entry)
                    and re.search(r"https?://|10\.\d{4,9}/", entry)):
                # A numbered entry under a source-list heading defines its marker; it is not a cited claim.
                result.append(Block(n, entry, "references"))
                continue
            if section == "body":
                source = SOURCE.search(line)
                if source and re.fullmatch(r"https?://[^\s()]+|\[[^]]+\]\(https?://[^\s()]+\)", source[1]):
                    prefix = line[:source.start()].strip()
                    if not prefix and result and result[-1].kind == "body" and result[-1].text.startswith(">"):
                        result[-1].text += " " + source[1]
                        continue
                    if prefix:
                        line = prefix + " " + source[1]
                    else:
                        result.append(Block(n, source[1], "unused"))
                        continue
            if section == "caption" and result and result[-1].kind == "caption" and result[-1].text.strip():
                if (not line.strip() or line.lstrip().startswith("|")
                        or re.search(r"\[\d+(?:,\s*\d+)*\](?!\()", line)):
                    section = "body"
            result.append(Block(n, line, section))
            continue
        result.append(Block(n, "", "body"))
    return result


def clauses(part):
    """Split only at a marker boundary followed by another independently cited clause."""
    start = cursor = depth = 0
    quote = None
    for boundary in CLAUSE.finditer(part):
        for char in part[cursor:boundary.start()]:
            if quote:
                if char == quote:
                    quote = None
            elif char in ('"', '“'):
                quote = '”' if char == '“' else '"'
            elif char == '(':
                depth += 1
            elif char == ')':
                depth = max(0, depth - 1)
        cursor = boundary.start()
        if depth or quote:
            continue
        rest = part[boundary.end():]
        if re.match(r"[^.!?\[\]]+\[[^\]]+\]", rest):
            yield part[start:boundary.start()]
            start = boundary.end()
    yield part[start:]

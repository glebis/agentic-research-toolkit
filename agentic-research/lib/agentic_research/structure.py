"""Line-preserving structural pass for research answers. No provider or network dependencies."""
import re
from dataclasses import dataclass

HEADING = re.compile(r"(?:primary\s+)?(?:sources|references|bibliography|works cited)", re.I)
CAPTION = re.compile(r"(?:cited (?:paper|study|article)|(?:citation|reference) for .+)", re.I)
NUMBER = re.compile(r"^\s*(?:[-*+]\s+)?(?:\[(\d+)\]:?|(\d+)[.)])\s+")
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
    section, fence = "body", None
    for n, raw in enumerate(text.splitlines(), 1):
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
            section = "body"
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

"""Mechanical checks against one decoded snapshot. No section or verdict inference."""
import re

MIN_CHARS = 15
# Diagnostic only. Folding punctuation must never manufacture a verbatim match.
_STYLE = str.maketrans({**dict.fromkeys("‘’“”\"'", '"'), **dict.fromkeys("‐‑‒–—−", "-")})


def single_excerpt(claim):
    """Only unambiguous guillemets. Preserve dialogue marks inside the excerpt."""
    if claim.count("«") == claim.count("»") == 1:
        before, _, rest = claim.partition("«")
        if "»" not in before:
            return rest.partition("»")[0].strip()
    return ""


def _find(page, part, offset):
    # Match the original text so offsets survive repeated whitespace and CRLF.
    pattern = r"\s+".join(map(re.escape, part.split()))
    if part[0].isalnum():
        pattern = r"(?<!\w)" + pattern
    if part[-1].isalnum():
        pattern += r"(?!\w)"
    return re.compile(pattern).search(page, offset)


def verify(page, excerpt, end=None):
    """Return exact source slices with half-open Unicode offsets, or no evidence.

    An explicit text-fragment end requests two ordered non-overlapping spans.
    Never join them into an invented continuous quotation.
    """
    parts = [excerpt.strip()]
    if end is not None:
        parts.append(end.strip())
    if not all(parts) or not page.strip():
        return dict(status="not-checked", reason="empty-input", spans=[])
    spans = []
    offset = 0
    for part in parts:
        match = _find(page, part, offset)
        if not match:
            reason = "absent"
            if len(parts) == 1:
                if _find(page.casefold(), part.casefold(), 0):
                    reason = "case-variant"
                elif _find(page.translate(_STYLE), part.translate(_STYLE), 0):
                    reason = "punctuation-variant"
                elif _find(page.translate(_STYLE).casefold(), part.translate(_STYLE).casefold(), 0):
                    reason = "case-and-punctuation-variant"
            return dict(status="quote-missing", reason=reason, spans=[])
        spans.append(dict(start=match.start(), end=match.end(), text=match.group()))
        offset = match.end()
    weak = sum(len(" ".join(part.split())) for part in parts) < MIN_CHARS
    return dict(status="quote-weak" if weak else "quote-located",
                reason="range" if end is not None else "verbatim", spans=spans)

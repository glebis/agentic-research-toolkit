"""Preserve Firecrawl Markdown and a separately hashed, inert HTML rendering."""
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile

from . import sections


class HeadedText(HTMLParser):
    """Emit ATX headings only from markup. RFCs also use span.hN inside pre."""
    ignored = {"script", "style", "template", "nav", "noscript", "head", "svg", "aside"}
    void = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
            "param", "source", "track", "wbr"}
    blocks = {"article", "blockquote", "div", "p", "section", "li", "tr", "td", "th", "pre", "hr", "br"}

    def __init__(self):
        super().__init__()
        self.lines = []
        self.pending = []
        self.skip = []
        self.heading = None
        self.nested = 0
        self.pre = 0

    def flush(self):
        text = " ".join("".join(self.pending).split())
        self.pending.clear()
        if text:
            if self.heading:
                text = "#" * self.heading[1] + " " + text
            elif text.startswith(("#", "~~~", "```")):
                text = "\\" + text
            self.lines.append(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.append(tag)
            return
        if ((tag == "code" and self.pre) or tag in self.ignored or "hidden" in attrs or attrs.get("aria-hidden") == "true"
                or attrs.get("role") == "navigation"):
            if tag not in self.void:
                self.skip.append(tag)
            return
        if tag == "pre":
            self.pre += 1
        if self.heading and tag == self.heading[0]:
            self.nested += 1
            return
        level = tag[1:] if tag.startswith("h") else ""
        if attrs.get("role") == "heading":
            level = attrs.get("aria-level")
        elif tag == "span" and self.pre:
            level = next((v[1:] for v in (attrs.get("class") or "").split()
                          if re.fullmatch("h[1-6]", v)), "")
        if level in ("1", "2", "3", "4", "5", "6"):
            self.flush()
            self.heading = (tag, int(level))
        elif tag == "img" and len(attrs.get("alt") or "") == 1:
            self.pending.append(attrs["alt"])  # decorative initial
        elif tag in self.blocks:
            self.pending.append(" ")

    def handle_endtag(self, tag):
        if self.skip:
            if self.skip[-1] == tag:
                self.skip.pop()
            return
        if tag == "pre" and self.pre:
            self.pre -= 1
        if self.heading and tag == self.heading[0]:
            if self.nested:
                self.nested -= 1
                return
            self.flush()
            self.heading = None
        elif tag in self.blocks:
            self.pending.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.pending.append(data)

    def render(self, html):
        self.feed(html)
        self.close()
        if self.heading or self.skip or self.pre:
            return ""
        self.flush()
        return "\n\n".join(self.lines)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write(path, text):
    # Replace the directory entry, never follow an existing destination symlink.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "snapshot"
        with staged.open("wb") as stream:
            stream.write(text.encode("utf-8"))
            if path.is_file() and not path.is_symlink():
                staged.chmod(path.stat().st_mode & 0o777)
            stream.flush()
            os.fsync(stream.fileno())
        staged.replace(path)


def save(url, out, data):
    """Keep Markdown authoritative. Never write provider metadata or credentials."""
    if not isinstance(data, dict):
        return False
    markdown = data.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        return False
    html = data.get("html")
    record = dict(version=1, url=url, markdown_sha256=digest(markdown))
    metadata = data.get("metadata")
    if isinstance(metadata, dict) and isinstance(metadata.get("url"), str):
        record["resolved_url_sha256"] = digest(metadata["url"])
    if isinstance(html, str) and html.strip():
        try:
            text = HeadedText().render(html)
        except (ValueError, AssertionError):
            text = ""
        # Do not persist scripts, hidden HTML, attributes or provider metadata.
        record.update(html_sha256=digest(html), text=text, text_sha256=digest(text))
    _write(Path(out), markdown)
    _write(Path(str(out) + ".structure.json"), json.dumps(record, ensure_ascii=False))
    return True


def _structure(path, url, markdown):
    """Read only a validated rendering bound to this exact Markdown snapshot."""
    sidecar = Path(str(path) + ".structure.json")
    try:
        if not sidecar.is_file() or sidecar.is_symlink():
            return None
        record = json.loads(sidecar.read_text(encoding="utf-8"))
        if (not isinstance(record, dict) or record.get("version") != 1 or record.get("url") != url
                or record.get("markdown_sha256") != digest(markdown)):
            return None
        text = record.get("text")
        if not isinstance(text, str) or not text or digest(text) != record.get("text_sha256"):
            return None
        if not re.fullmatch("[a-f0-9]{64}", str(record.get("html_sha256"))):
            return None
    except (OSError, ValueError):
        return None
    return text, dict(source=sidecar.name, text_sha256=record["text_sha256"],
                      html_sha256=record["html_sha256"], resolved_url_sha256=record.get("resolved_url_sha256"))


def definition_warning(path, url, markdown, claim):
    if any(sections.FUNCTION_TITLE.fullmatch(h[3]) for h in sections.headings(markdown)):
        return sections.definition_warning(markdown, claim, url)
    saved = _structure(path, url, markdown)
    if saved:
        text, provenance = saved
        warning = sections.definition_warning(text, claim, url)
        flat = " ".join(markdown.split())
        if warning and all(warning[k] in flat for k in ("scope", "definition")):
            return dict(warning, **provenance)
    return None


def supplement(path, url, markdown, claim, excerpt):
    """Return a separate location and source span, never a Markdown offset."""
    saved = _structure(path, url, markdown)
    if not saved:
        return None
    text, provenance = saved
    # Never infer scope from a rendering with missing or extra copies.
    needle = " ".join(excerpt.split())
    copies = " ".join(markdown.split()).count(needle)
    if not copies or copies != " ".join(text.split()).count(needle):
        return None
    location = sections.locate(text, claim, url, excerpt)
    if location["status"] == "unknown" or (copies > 1 and location["status"] == "elsewhere"):
        return None
    return dict(location, **provenance)

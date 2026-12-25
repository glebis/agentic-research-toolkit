"""Does each evidence value appear in the saved copy of the page it cites?

Uses the page's full visible text, never an article extractor: extractors drop
prices and table cells, and a value they drop would look like a false claim.
Finding a value proves only that it is printed there. Conditions around it
still need a reader.
"""
import csv
import io
import re
from html.parser import HTMLParser
from pathlib import Path

from . import quotes

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SKIP = {"script", "style", "noscript", "template", "svg"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in SKIP
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in SKIP and self.hidden:
            self.hidden -= 1
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def text(path):
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<(?:html|body|div|table|p)\b", raw[:20000], re.I):
        return raw
    parser = _Text()
    parser.feed(raw)
    return re.sub(r"[ \t\r\f\v]+", " ", "".join(parser.parts))


def numbers(value):
    return {float(n.replace(",", "")) for n in NUMBER.findall(value)}


def _row(page, row):
    printed, _, computed = (row.get("excerpt") or row["value"]).partition("=")
    if quotes.verify(page, printed)["status"] == "quote-missing":
        missing = sorted(numbers(printed) - numbers(page))
        if missing or not numbers(printed):
            return f"not on the saved page: {', '.join(f'{n:g}' for n in missing) or printed.strip()}"
    return f"calculated value, check the arithmetic: {row.get('excerpt') or row['value']}" if computed else None


def check(ledger, base, pages=None):
    """Return (checked, problems). A source names its copy in `saved`, or `pages` holds <source id>.*"""
    base, found, problems, checked = Path(base), {}, [], 0
    for source in ledger["sources"]:
        path = base / source["saved"] if source.get("saved") else None
        if path is None and pages:
            path = next(iter(sorted(Path(pages).glob(source["id"] + ".*"))), None)
        if path is not None and path.is_file():
            found[source["id"]] = text(path)
        elif source.get("saved"):
            problems.append(f"{source['id']}: saved copy {source['saved']} is missing")
    for claim in ledger["claims"]:
        for row in claim["evidence"]:
            if row["source_id"] in found:
                checked += 1
                problem = _row(found[row["source_id"]], row)
                if problem:
                    problems.append(f"{claim['id']}: {problem}")
    return checked, problems


WORDS = {"eligible": "eligible", "fits": "eligible", "pass": "eligible", "yes": "eligible",
         "excluded": "excluded", "does not fit": "excluded", "fail": "excluded", "no": "excluded",
         "pending": "pending", "unknown": "pending"}


def table(path, standings):
    """Compare a delivered CSV (name first, verdict in any column) with the gate."""
    want = {s.candidate["name"].casefold(): s.status for s in standings}
    seen, problems = set(), []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for cells in csv.reader(handle):
            name = cells[0].strip().casefold() if cells else ""
            if name not in want:
                continue
            verdicts = {WORDS[c.strip().casefold()] for c in cells[1:] if c.strip().casefold() in WORDS}
            seen.add(name)
            if verdicts != {want[name]}:
                problems.append(f"{cells[0]}: the table says {', '.join(sorted(verdicts)) or 'nothing'}, the gate says {want[name]}")
    return problems + [f"{name}: missing from the table" for name in sorted(set(want) - seen)]


LABEL = {"eligible": "fits", "excluded": "does not fit", "pending": "unknown"}


def verdicts(standings):
    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(["name", "verdict"])
    rows.writerows([s.candidate["name"], LABEL[s.status]] for s in standings)
    return out.getvalue()

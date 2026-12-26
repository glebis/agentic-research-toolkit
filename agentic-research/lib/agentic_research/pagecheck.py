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
from .ledger import Wrong

# A minus sign counts only when it starts the number: not in 10-15, 2026-12-01, --15 or "- 15" in a list.
NUMBER = re.compile(r"(?:(?<![\w%)\]-])([-−–])[€$£]?)?(\d[\d,]*(?:\.\d+)?)")
RANGE = re.compile(r"\d[%€$£]? $")  # "10 –15" may be a range or two table cells
PERIODS = {"hour": r"hours?|hourly|hr|stunden?", "day": r"days?|daily|täglich|pro tag",
           "week": r"weeks?|weekly|wk|wochen?|wöchentlich", "month": r"months?|monthly|mo|monate?|monatlich",
           "quarter": r"quarters?|quarterly|quartale?", "year": r"years?|yearly|yr|annual|annually|annum|jahre?|jährlich"}
CURRENCIES = {"EUR": r"€|\bEUR\b|\beuros?\b", "USD": r"\$|\bUSD\b|\bdollars?\b", "GBP": r"£|\bGBP\b|\bpounds?\b"}
# "/month", "per year", "per user per month": wording that ties a period to the number before it.
TIED = re.compile(r"\s*(?:[A-Z]{3}\s*)?(?:(?:/|per\b)\s*[a-z]+\s*)?(?:/|\b(?:per|an?|each|every)\b)\s*([a-z]+)", re.I)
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


def _float(match):
    return float(match[2].replace(",", "")) * (-1 if match[1] else 1)


def numbers(value):
    """Signed numbers in a text. Where a dash may be a range or a minus, both signs count."""
    out = set()
    for m in NUMBER.finditer(value):
        out.add(_float(m))
        if m[1] and RANGE.search(value[max(0, m.start() - 3):m.start()]):
            out.add(-_float(m))
    return out


def periods(text):
    return {name for name, words in PERIODS.items() if re.search(rf"\b(?:{words})\b", text, re.I)}


def currencies(text):
    return {name for name, signs in CURRENCIES.items() if re.search(signs, text, re.I)}


def _period_near(before, after):
    tied = TIED.match(after)
    return tied and periods(tied[1]) or periods(before) | periods(after)


def _currency_near(before, after):
    return currencies(before[-5:]) | currencies(after[:9])


def _other_unit(page, printed):
    """A period or currency the page contradicts or never prints. Silent when the page is unclear."""
    wanted, found = numbers(printed), list(NUMBER.finditer(page))
    places = []
    for i, m in enumerate(found):
        if {_float(m), -_float(m)} & wanted:
            start = max(found[i - 1].end() if i else 0, m.start() - 40)
            end = min(found[i + 1].start() if i + 1 < len(found) else len(page), m.end() + 40)
            # The currency sign may sit inside the match, after a minus.
            places.append((page[start:m.start(2)], page[m.end():end]))
    for units, near in ((periods, _period_near), (currencies, _currency_near)):
        claimed = units(printed)
        if len(claimed) != 1:
            continue
        seen = [near(*place) for place in places]
        if any(claimed <= s for s in seen):
            continue
        others = sorted(set().union(*seen))
        if others or not claimed <= units(page):
            says = f"the page has {' or '.join(others)} there" if others else "the page never mentions it"
            line = f"the number is on the saved page, but not with {min(claimed)} ({says}): {printed.strip()}"
            return Wrong(line) if others else line
    return None


def _row(page, row):
    printed, _, computed = (row.get("excerpt") or row["value"]).partition("=")
    stated, on_page = numbers(printed), numbers(page)
    flipped = sorted(n for n in stated - on_page if -n in on_page)
    if flipped:
        return Wrong(f"opposite sign on the saved page: {', '.join(f'{n:g}' for n in flipped)}")
    if quotes.verify(page, printed)["status"] == "quote-missing":
        missing = sorted(stated - on_page)
        if not missing and stated:
            unit = _other_unit(page, printed)
            if unit:
                return unit
        if missing:
            return Wrong(f"not on the saved page: {', '.join(f'{n:g}' for n in missing)}")
        if not stated:  # wording may be a fair summary, so a person should look
            return f"not on the saved page: {printed.strip()}"
    return f"calculated value, check the arithmetic: {row.get('excerpt') or row['value']}" if computed else None


def within(root, path):
    return Path(path).resolve().is_relative_to(Path(root).resolve())


def check(ledger, base, pages=None, root=None):
    """Return (checked, problems). A source names its copy in `saved`, or `pages` holds <source id>.*
    Clear errors are `Wrong`. With `root`, copies outside that folder are reported and never opened."""
    base, found, problems, checked, skipped = Path(base), {}, [], 0, []
    for source in ledger["sources"]:
        path = base / source["saved"] if source.get("saved") else None
        if path is None and pages:
            path = next(iter(sorted(Path(pages).glob(source["id"] + ".*"))), None)
        if path is not None and root is not None and not within(root, path):
            problems.append(f"{source['id']}: saved copy is outside the project, so it was not opened")
        elif path is not None and path.is_file():
            found[source["id"]] = text(path)
        elif source.get("saved"):
            problems.append(Wrong(f"{source['id']}: saved copy {source['saved']} is missing"))
    absent = {s["id"] for s in ledger["sources"] if s.get("saved")} - set(found)
    for claim in ledger["claims"]:
        for row in claim["evidence"]:
            if row["source_id"] in found:
                checked += 1
                problem = _row(found[row["source_id"]], row)
                if problem:
                    problems.append(type(problem)(f"{claim['id']}: {problem}"))
            elif row["source_id"] not in absent:
                skipped.append(row["source_id"])
    if skipped:
        names = ", ".join(dict.fromkeys(skipped))
        problems.append(f"{len(skipped)} evidence value{'s' * (len(skipped) > 1)} not looked up, no saved page for: {names}")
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
                problems.append(Wrong(f"{cells[0]}: the table says {', '.join(sorted(verdicts)) or 'nothing'}, the gate says {want[name]}"))
    return problems + [Wrong(f"{name}: missing from the table") for name in sorted(set(want) - seen)]


LABEL = {"eligible": "fits", "excluded": "does not fit", "pending": "unknown"}


def verdicts(standings):
    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(["name", "verdict"])
    rows.writerows([s.candidate["name"], LABEL[s.status]] for s in standings)
    return out.getvalue()

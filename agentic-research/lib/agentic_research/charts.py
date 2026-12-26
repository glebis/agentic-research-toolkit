"""Charts for Tufte reports: standalone SVG in which every mark traces to a ledger claim.

A chart draws only what the ledger supports. A missing value is a gap, never a zero and
never interpolated; an unverified claim is listed but not drawn; an inference or a conflict
is drawn hollow. Each chart is laid out twice, for a page and for a phone, so labels keep
their size, and carries its numbers in a table. No scripts.
"""
import math
import re
import statistics
from dataclasses import dataclass, field
from html import escape

from . import ledger, shortlist

FORMS = ("dots", "bars", "shares", "slope", "trend", "multiples", "sparklines", "strip", "scatter", "tiles")
SINGLE = ("bars", "strip", "scatter", "tiles")  # one period only
PATHS = ("trend", "multiples", "sparklines")  # three periods or more
WIDE, NARROW = 660, 340
SIZE = 15  # label size in SVG units; one unit is about one CSS pixel
PERIOD = re.compile(r"(\d{4})(?:-(?:Q([1-4])|S([12])|(\d{2})(?:-(\d{2}))?))?")
NUMBER = r"[-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
# Equal tiles, roughly where each country sits, keyed by Eurostat's codes: (column, row).
EUROPE = {
    "IS": (0, 0), "NO": (4, 0), "SE": (5, 0), "FI": (6, 0), "DK": (4, 1), "EE": (6, 1),
    "IE": (0, 2), "UK": (1, 2), "NL": (3, 2), "DE": (4, 2), "PL": (5, 2), "LV": (6, 2),
    "BE": (2, 3), "LU": (3, 3), "CZ": (4, 3), "SK": (5, 3), "LT": (6, 3),
    "FR": (2, 4), "CH": (3, 4), "AT": (4, 4), "HU": (5, 4), "RO": (6, 4),
    "PT": (0, 5), "ES": (1, 5), "IT": (3, 5), "SI": (4, 5), "HR": (5, 5), "BG": (6, 5),
    "BA": (4, 6), "RS": (5, 6), "MK": (6, 6), "TR": (7, 6),
    "MT": (3, 7), "ME": (4, 7), "AL": (5, 7), "EL": (6, 7), "CY": (7, 7),
}


class ChartError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ChartError(message)


@dataclass
class Series:
    name: str
    points: list  # (period, value or None, claim ID or None), in time order
    emphasis: bool = False
    against: tuple = None  # scatter: (horizontal value, claim ID)
    interval: tuple = None  # dots: (low, high) around the latest value
    place: str = ""  # tiles: country code
    total: float = 0  # shares: the whole


@dataclass
class Chart:
    id: str
    form: str
    title: str
    unit: str
    note: str = ""
    series: list = field(default_factory=list)
    limit: dict = field(default_factory=dict)  # min and/or max, inclusive like a gate, plus label
    parts: list = field(default_factory=list)  # shares: exclusive, exhaustive parts in drawing order
    highlight: str = ""  # shares: the part the title is about
    against: str = ""  # scatter: what the horizontal axis measures
    interval: str = ""  # dots: what the interval is, such as "95% confidence interval"
    key: dict = field(default_factory=dict)  # the number that stands for this chart among the findings
    ordered: bool = False  # dots and bars: rows have an order of their own, such as decades
    warnings: list = field(default_factory=list)
    status: dict = field(default_factory=dict)  # claim ID -> claim status

    @property
    def claim_ids(self):
        cited = [c for s in self.series for c in (*(p[2] for p in s.points), s.against and s.against[1]) if c]
        return list(dict.fromkeys(cited))

    @property
    def periods(self):
        return self.parts or sorted({p for s in self.series for p, _, _ in s.points}, key=when)

    def drawn(self, point):
        return point[1] is not None and self.status.get(point[2]) != "unverified"

    def show(self, value):
        places = [len(shortlist.fmt(v).partition(".")[2]) for v in values(self)]
        return fmt(value, max(places) if max(places) <= 4 else 0)

    def solid(self, point):
        return self.status.get(point[2]) == "supported"


# --- loading -----------------------------------------------------------------

def when(period):
    """Decimal year for 2024, 2024-S2, 2024-Q3, 2024-07 or 2024-07-15."""
    match = PERIOD.fullmatch(str(period))
    require(match, f"invalid period {period!r}; use YYYY, YYYY-S1, YYYY-Q1, YYYY-MM or YYYY-MM-DD")
    year, quarter, half, month, day = match.groups()
    if day:
        require(ledger.iso_date(str(period)), f"invalid date {period!r}")
    if month:
        require(1 <= int(month) <= 12, f"invalid month {period!r}")
        return int(year) + (int(month) - 1) / 12 + (int(day or 1) - 1) / 372
    return int(year) + (int(quarter or 1) - 1) / 4 + (int(half or 1) - 1) / 2


def number(value, label):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    require(value is None or ok, f"{label}: value must be a finite number or null")
    return value


def states(claim, value, key=None):
    """Does the claim give this number, and for this period or part when it lists `key: value` pairs?"""
    texts = [claim["statement"], *(f"{r.get('excerpt', '')} {r.get('value', '')}" for r in claim["evidence"])]
    text = " ; ".join(texts)

    def same(raw):
        return math.isclose(abs(float(raw.replace(",", "").lstrip("-−"))), abs(value), rel_tol=1e-9)

    listed = re.findall(rf"(?<![\w-]){re.escape(str(key))}\s*[:=]\s*({NUMBER})", text)
    return any(map(same, listed or re.findall(NUMBER, text)))


def transcribed(chart, claims, where, cid, value, key):
    if not states(claims[cid], value, key):
        chart.warnings.append(f"{chart.id}/{where}: claim {cid} never states {shortlist.fmt(value)}; check the transcription")


def load(raw, claims):
    """Validate one chart specification against the claims of a validated ledger."""
    require(isinstance(raw, dict), "chart must be an object")
    key, form = raw.get("id"), raw.get("form")
    require(isinstance(key, str) and shortlist.ID.fullmatch(key), f"invalid chart ID {key!r}")
    require(form in FORMS, f"{key}: form must be one of {', '.join(FORMS)}")
    for name in ("title", "unit", *(["against"] if form == "scatter" else [])):
        require(ledger.string(raw.get(name)), f"{key}: {name} is required")
    for name in ("note", "interval"):
        require(name not in raw or ledger.string(raw[name]), f"{key}: {name} must be nonempty text")
    chart = Chart(key, form, raw["title"], raw["unit"], raw.get("note", ""), limit=load_limit(raw, key, form),
                  against=raw.get("against", ""), interval=raw.get("interval", ""), ordered=raw.get("ordered", False))
    require(isinstance(chart.ordered, bool), f"{key}: ordered must be true or false")
    if form == "shares":
        chart.parts, chart.highlight = raw.get("parts"), raw.get("highlight", "")
        require(isinstance(chart.parts, list) and 2 <= len(chart.parts) <= 5 and all(map(ledger.string, chart.parts))
                and len(set(chart.parts)) == len(chart.parts), f"{key}: parts must be two to five distinct names")
        require(chart.highlight in ("", *chart.parts), f"{key}: highlight must name a part")
    rows = raw.get("series")
    require(isinstance(rows, list) and rows, f"{key}: series must be a nonempty list")
    names = set()
    for row in rows:
        require(isinstance(row, dict) and ledger.string(row.get("name")), f"{key}: every series needs a name")
        require(row["name"] not in names, f"{key}: duplicate series {row['name']!r}")
        names.add(row["name"])
        chart.series.append(load_series(chart, row, claims))
    check_form(chart)
    chart.key = load_key(chart, raw.get("key", {}))
    return chart


def load_limit(raw, key, form):
    limit = raw.get("limit", {})
    require(isinstance(limit, dict) and set(limit) <= {"min", "max", "label"}, f"{key}: limit takes min, max and label")
    require(not limit or "min" in limit or "max" in limit, f"{key}: limit needs min or max")
    require("label" not in limit or ledger.string(limit["label"]), f"{key}: limit label must be nonempty text")
    for side in ("min", "max"):
        require(side not in limit or number(limit[side], key) is not None, f"{key}: limit needs a number")
    require(not limit or form in ("dots", "bars", "trend"), f"{key}: a limit is drawn on dots, bars and trend only")
    return limit


def spoken(period):
    """2026-S1 as a reader would say it; years and dates stay as they are."""
    half = re.fullmatch(r"(\d{4})-S([12])", period)
    return f"{'first' if half[2] == '1' else 'second'} half of {half[1]}" if half else period


def load_key(chart, key):
    """The key number is looked up in the chart's own data, so it cannot disagree with the marks."""
    if key == {}:
        return {}
    where, axis = f"{chart.id}: key", "part" if chart.parts else "period"
    require(isinstance(key, dict) and set(key) <= {"series", axis, "against", "prefix", "suffix", "unit", "digits", "finding"},
            f"{where} takes series, {axis}, prefix, suffix, unit, digits and finding")
    require(all(isinstance(key.get(k, ""), str) for k in ("prefix", "suffix", "unit", "finding")), f"{where} prefix, suffix, unit and finding must be text")
    digits = key.get("digits")
    require(digits is None or (type(digits) is int and 0 <= digits <= 6), f"{where} digits must be a whole number from 0 to 6")
    series = next((s for s in chart.series if s.name == key.get("series")), None)
    require(series, f"{where} must name a series")
    if key.get("against"):
        require(series.against and chart.drawn((None, *series.against)), f"{where} has no verified value")
        point = (series.points[0][0], *series.against)
        shown = fmt(point[1])
    else:
        at = str(key.get(axis, chart.periods[-1]))
        point = next((p for p in series.points if p[0] == at and chart.drawn(p)), None)
        require(point, f"{where} has no verified value")
        shown = f"{point[1] / series.total * 100:.0f}%" if chart.parts else chart.show(point[1])
    if digits is not None and not chart.parts:
        shown = f"{point[1]:,.{digits}f}"  # rounded for the row; the chart keeps the exact value
    label = (f"{point[0]}, {series.name}" if chart.parts else f"{series.name}, {spoken(point[0])}") + ("" if chart.solid(point) else f" ({chart.status[point[2]]})")
    return {"value": key.get("prefix", "") + shown + key.get("suffix", ""), "label": label,
            "unit": key.get("unit", ""), "finding": key.get("finding", "")}


def load_series(chart, row, claims):
    name, where = row["name"], f"{chart.id}/{row['name']}"
    axis = "part" if chart.form == "shares" else "period"
    require(isinstance(row.get("emphasis", False), bool), f"{where}: emphasis must be true or false")
    require(isinstance(row.get("points"), list) and row["points"], f"{where}: points must be a nonempty list")

    def cited(point, field_name="claim"):
        cid = point.get(field_name, row.get(field_name, row.get("claim")))
        require(cid is None or (isinstance(cid, str) and cid in claims), f"{where}: unknown claim {cid!r}")
        if cid is not None:
            chart.status[cid] = claims[cid]["status"]
        return cid

    series, seen = Series(name, [], row.get("emphasis", False)), set()
    for point in row["points"]:
        require(isinstance(point, dict) and axis in point and "value" in point, f"{where}: a point needs {axis} and value")
        at, value, cid = str(point[axis]), number(point["value"], where), cited(point)
        require(at in chart.parts if chart.parts else when(at) is not None, f"{where}: unknown part {at!r}")
        require(at not in seen, f"{where}: duplicate {axis} {at}")
        seen.add(at)
        require(value is None or cid is not None, f"{where} {at}: a plotted value needs a claim")
        if value is not None:
            transcribed(chart, claims, f"{name} {at}", cid, value, at)
        series.points.append((at, value, cid))
        if chart.form == "scatter":
            other, source = number(point.get("against"), where), cited(point, "against_claim")
            require(other is None or source is not None, f"{where}: against needs a claim")
            series.against = (other, source)
            if other is not None:
                transcribed(chart, claims, f"{name} {chart.against}", source, other, at if source != cid else None)
        if "low" in point or "high" in point:
            low, high = number(point.get("low"), where), number(point.get("high"), where)
            require(chart.form == "dots" and chart.interval, f"{where}: an interval belongs on dots and needs its kind named")
            require(None not in (low, value, high) and low <= value <= high, f"{where}: interval must contain its value")
            series.interval = (low, high)
            for bound in (low, high):
                transcribed(chart, claims, f"{name} interval", cid, bound, None)
    series.points.sort(key=lambda p: chart.parts.index(p[0]) if chart.parts else when(p[0]))
    if chart.form == "tiles":
        series.place = row.get("place")
        require(series.place in EUROPE, f"{where}: place must be a European country code such as DE or EL")
    if chart.form == "shares":
        counts = [p[1] for p in series.points]
        require(seen == set(chart.parts) and None not in counts, f"{where}: give every part a count, even 0")
        require(min(counts) >= 0, f"{where}: a negative part has no share of a whole; use bars")
        total = number(row.get("total"), where)
        require(total and math.isclose(math.fsum(counts), total, rel_tol=1e-9),
                f"{where}: parts add to {round(math.fsum(counts), 10):g}, which must equal the stated total")
        series.total = total
        require(all(chart.drawn(p) for p in series.points), f"{where}: shares need verified counts for every part")
    return series


def check_form(chart):
    key, form, count = chart.id, chart.form, len(chart.periods)
    if form != "shares":
        shapes = {re.sub(r"\d+", "0", p) for p in chart.periods}
        require(len(shapes) == 1, f"{key}: use one period format throughout")
    if form == "slope":
        require(count == 2, f"{key}: a slope compares exactly two periods")
    if form == "dots":
        require(count <= 2, f"{key}: dots take one period, or two for before and after")
        require(count == 1 or not chart.interval, f"{key}: show intervals for one period")
    if form in SINGLE:
        require(count == 1, f"{key}: {form} shows one period")
    if form in PATHS:
        require(count >= 3, f"{key}: {form} needs at least three periods; use slope or dots")
    require(form != "trend" or len(chart.series) <= 6, f"{key}: more than six lines tangle; use multiples")
    if form in ("strip", "scatter"):
        require(sum(s.emphasis for s in chart.series) <= 4, f"{key}: name at most four series")
    if form == "tiles":
        places = [s.place for s in chart.series]
        require(len(set(places)) == len(places), f"{key}: one series per country")
    drawn = [s for s in chart.series if any(chart.drawn(p) for p in s.points)]
    if form == "scatter":
        drawn = plotted(chart)
    require(drawn, f"{key}: no verified value to draw")
    require(form not in ("strip", "scatter") or len(drawn) >= 5, f"{key}: {form} needs at least five values; list them instead")


def plotted(chart):
    """Scatter points with both coordinates verified."""
    return [s for s in chart.series if chart.drawn(s.points[0]) and chart.drawn((None, *s.against))]


def from_criterion(sl, key):
    """A shortlist criterion as dots against its limit, or None when a chart adds nothing."""
    rule = sl.criteria[key]
    if rule.get("unit") == "boolean":
        return None
    chart = Chart(f"limit-{key}", "dots", rule["title"], rule.get("unit", ""),
                  limit={k: rule[k] for k in ("min", "max") if k in rule})
    for standing in sl.standings:
        known = key not in standing.unknown
        cid = standing.candidate.get("observations", {}).get(key, {}).get("claim")
        if cid:
            chart.status[cid] = sl.claims[cid]["status"]
        value = standing.values.get(key) if known else None
        chart.series.append(Series(standing.candidate["name"], [(sl.data["date"][:4], value, cid)], key in standing.failed))
    if any(s.emphasis for s in chart.series):
        chart.note = "Red marks a value outside the limit."
    return chart if sum(chart.drawn(s.points[0]) for s in chart.series) >= 2 else None


# --- drawing -----------------------------------------------------------------

def fmt(value, places=0):
    """The report's exact number, padded to `places` so 20 lines up with 32.5."""
    whole, _, frac = shortlist.fmt(value).partition(".")
    frac = frac.ljust(places, "0")
    return (whole + (f".{frac}" if frac else "")).replace("-", "−")


def width_of(text, size=SIZE):
    """Generous estimate: the report's serif is whatever the reader has installed."""
    return len(text) * size * 0.52


def text(x, y, value, cls="", anchor="start"):
    return f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}">{escape(value)}</text>'


def line(x1, y1, x2, y2, cls):
    return f'<line class="{cls}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>'


def dot(x, y, r, *classes):
    return f'<circle class="{" ".join(c for c in ("dot", *classes) if c)}" cx="{x:.1f}" cy="{y:.1f}" r="{r}"/>'


def scale(lo, hi, start, end):
    span = (hi - lo) or 1
    return lambda v: start + (v - lo) / span * (end - start)


def spread(wanted, gap, top, bottom):
    """Move labels apart by at least `gap`: crowded ones form a block centred on where they belong."""
    order = sorted(range(len(wanted)), key=lambda i: wanted[i])
    blocks = []  # [centre, indexes]
    for i in order:
        blocks.append([wanted[i], [i]])
        while len(blocks) > 1 and blocks[-1][0] - blocks[-2][0] < gap * (len(blocks[-1][1]) + len(blocks[-2][1])) / 2:
            members = blocks[-2][1] + blocks.pop()[1]
            blocks[-1] = [sum(wanted[m] for m in members) / len(members), members]
    placed = [centre + gap * (n - (len(members) - 1) / 2) for centre, members in blocks for n in range(len(members))]
    for n, y in enumerate(placed):
        placed[n] = max(y, top + gap * n)
    for n in range(len(placed) - 1, -1, -1):
        placed[n] = min(placed[n], bottom - gap * (len(placed) - 1 - n))
    out = [0.0] * len(wanted)
    for i, y in zip(order, placed):
        out[i] = y
    return out


def ticks(lo, hi, count=4):
    """Round numbers strictly inside the data range."""
    if hi <= lo:
        return []
    raw = (hi - lo) / count
    base = 10 ** math.floor(math.log10(raw))
    step = next(m * base for m in (1, 2, 2.5, 5, 10) if m * base >= raw)
    first = math.ceil(lo / step)
    return [round(n * step, 10) for n in range(first, math.floor(hi / step) + 1)]


def runs(chart, series):
    """Consecutive drawn points. A period other series report and this one lacks ends the run."""
    have = {p[0]: p for p in series.points}
    out, current = [], []
    for period in chart.periods:
        point = have.get(period)
        if point and chart.drawn(point):
            current.append(point)
        elif current:
            out.append(current)
            current = []
    return out + ([current] if current else [])


def values(chart):
    return [p[1] for s in chart.series for p in s.points if chart.drawn(p)]


def path(chart, series, x, y, cls):
    parts = []
    for run in runs(chart, series):
        if len(run) == 1:
            parts.append(dot(x(when(run[0][0])), y(run[0][1]), 2, cls))
            continue
        points = " ".join(f"{x(when(p)):.1f},{y(v):.1f}" for p, v, _ in run)
        parts.append(f'<polyline class="line {cls}" points="{points}"/>')
    return "".join(parts)


def hot(cx, cy, label, width, shown="", reach=12):
    """A hover target larger than its mark. The table below the chart holds the same number."""
    half = width_of(label) / 2 + 2
    lx = min(max(cx, half), width - half)
    ly = cy - 11 if cy > 26 else cy + 22
    return (f'<g class="hot"><circle class="hit" cx="{cx:.1f}" cy="{cy:.1f}" r="{reach}"/>{shown}'
            f'<g class="tip">{dot(cx, cy, 4)}{text(lx, ly, label, "halo", "middle")}</g></g>')


def svg(chart, width, height, body, cls):
    return (f'<svg class="chart {cls}{" focus" if any(s.emphasis for s in chart.series) else ""}" viewBox="0 0 {width} {height:.0f}" role="img" '
            f'aria-label="{escape(chart.title, quote=True)}. Values are in the table below.">{"".join(body)}</svg>')


def wash(x, y, width, height):
    """A pale band that ties a highlighted row or panel to the highlighted words in the text."""
    return f'<rect class="wash" x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"/>'


def tone(series):
    return "hi" if series.emphasis else ""


def limits(chart):
    label = chart.limit.get("label", "")
    for side, word in (("min", "at least"), ("max", "at most")):
        if side in chart.limit:
            yield chart.limit[side], f"{label or word} {fmt(chart.limit[side])}"


def draw_dots(chart, width):
    periods = chart.periods
    last = periods[-1]

    def end(series):
        return next((p for p in series.points if p[0] == last and chart.drawn(p)), None)

    # Largest first, unless the rows have their own order; rows without a verified value close the list.
    rows = chart.series if chart.ordered else sorted(chart.series, key=lambda s: (end(s) is None, -(end(s)[1] if end(s) else 0)))
    caps = list(limits(chart))
    found = values(chart) + [v for v, _ in caps] + [b for s in rows for b in s.interval or ()]
    lo, hi = min(0, *found), max(0, *found)
    left = min(max(width_of(s.name) for s in rows) + 14, width * 0.42)
    right = max(width_of(chart.show(v)) for v in values(chart)) + 14
    step, top = 25, (22 if caps else 4) + (22 if len(periods) == 2 else 0)
    x = scale(lo, hi, left + 6, width - right - 6)
    bottom = top + step * len(rows)
    body = []
    if len(periods) == 2:
        lead = next((s for s in rows if len([p for p in s.points if chart.drawn(p)]) == 2), None)
        if lead:
            a, b = (x(p[1]) for p in lead.points)
            close = abs(a - b) < width_of(periods[0]) + 14
            sides = (("end", "start") if a <= b else ("start", "end")) if close else ("middle", "middle")
            nudge = (3 if a <= b else -3) if close else 0
            body += [text(a - nudge, top - 6, periods[0], "mute", sides[0]), text(b + nudge, top - 6, periods[1], "mute", sides[1])]
    for value, label in caps:
        at = x(value)
        half = width_of(label) / 2
        body += [line(at, 20, at, bottom, "limit"),
                 text(min(max(at, half), width - half), 14, label, "mute", "middle")]
    for n, series in enumerate(rows):
        y = top + step * (n + 0.5)
        point, cls = end(series), tone(series)
        if series.emphasis:
            body.insert(0, wash(0, y - step / 2 + 1, width, step - 2))
        body.append(text(0, y + 5, series.name, cls or "ink"))
        if chart.form == "dots":
            body.append(line(left, y, width - right, y, "guide"))
        if point is None:
            body.append(text(left + 6, y + 5, "not verified", "mute halo"))
            continue
        start = next((p for p in series.points if p[0] != last and chart.drawn(p)), None)
        if start:
            body.append(line(x(start[1]), y, x(point[1]), y, f"span {cls}"))
            before = hot(x(start[1]), y, f"{start[0]}: {chart.show(start[1])}", width, dot(x(start[1]), y, 3.5, "open", cls))
            close = abs(x(start[1]) - x(point[1])) < 8  # draw the open dot on top, or it would vanish
            if not close:
                body.append(before)
        if series.interval:
            body.append(line(x(series.interval[0]), y, x(series.interval[1]), y, f"span {cls}"))
        if chart.form == "bars":
            a, b = sorted((x(0), x(point[1])))
            body.append(f'<rect class="bar {cls}{"" if chart.solid(point) else " open"}" x="{a:.1f}" y="{y - 6:.1f}" width="{b - a:.1f}" height="12"/>')
            body.append(text(width, y + 5, chart.show(point[1]), cls or "ink", "end"))
            continue
        body.append(dot(x(point[1]), y, 4.5, "" if chart.solid(point) else "open", cls))
        if start and close:
            body.append(before)
        if start and series.emphasis:  # the title is about this row, so print the value it moved from
            label, a, b = chart.show(start[1]), x(start[1]), x(point[1])
            wide = width_of(label) + 9
            after = a >= b and a + wide <= width - right or a < b and a - wide < left
            body.append(text(max(a, b if a < b else a) + 9, y + 4, label, "hi small halo") if after
                        else text(min(a, b) - 9, y + 4, label, "hi small halo", "end"))
        body.append(text(width, y + 5, chart.show(point[1]), cls or "ink", "end"))
    return width, bottom + 4, body


def draw_slope(chart, width):
    first, last = chart.periods
    ends = [({p[0]: p for p in s.points if chart.drawn(p)}, s) for s in chart.series]
    ends = [(have, s) for have, s in ends if have]
    found = values(chart)
    gap = 18
    height = max(280, gap * len(ends) + 60)
    top, bottom = 34, height - 34
    y = scale(max(found), min(found), top + 6, bottom - 6)
    number_width = max(width_of(chart.show(v)) for v in found) + 10
    name_width = min(max(width_of(s.name) for _, s in ends) + 10, width * 0.4)
    # The name sits once, on the right; the left column carries values only.
    x1, x2 = number_width + 8, width - number_width - name_width - 8
    body = [text(x1, 15, first, "mute", "middle"), text(x2, 15, last, "mute", "middle"),
            line(x1, 24, x1, bottom, "guide"), line(x2, 24, x2, bottom, "guide")]
    for column, period in ((x1, first), (x2, last)):
        rows = [(have.get(period), s) for have, s in ends if have.get(period) or column == x2]
        # A series that ends early is still named, level with the value it does have.
        spots = [y((point or ends_of(ends, s))[1]) for point, s in rows]
        for (point, s), spot, at in zip(rows, spots, spread(spots, gap, top, height - 10)):
            side = -1 if column == x1 else 1
            cls = tone(s) or "ink"
            if abs(at - spot) > 3 and point:
                body.append(line(column + side * 4, spot, column + side * 9, at, "leader"))
            shown = chart.show(point[1]) if point else "no value"
            if side < 0:
                body.append(text(column - 11, at + 5, shown, cls, "end"))
            else:
                body.append(text(column + 11, at + 5, f"{shown}  {s.name}", cls))
    for have, s in sorted(ends, key=lambda e: e[1].emphasis):
        cls = tone(s)
        if len(have) == 2:
            body.append(line(x1, y(have[first][1]), x2, y(have[last][1]), f"line {cls}"))
        for period, column in ((first, x1), (last, x2)):
            if period in have:
                body.append(dot(column, y(have[period][1]), 3.5, "" if chart.solid(have[period]) else "open", cls))
    return width, height, body


def ends_of(ends, series):
    return next(iter(next(have for have, s in ends if s is series).values()))


def draw_trend(chart, width):
    caps = list(limits(chart))
    found = values(chart)
    lo, hi = min(found), max(found)
    y_lo, y_hi = min([lo, *(v for v, _ in caps)]), max([hi, *(v for v, _ in caps)])
    times = [when(p) for p in chart.periods]
    height = 330 if width == WIDE else 300
    top, base = 16, height - 34
    left = max(width_of(chart.show(v)) for v in (lo, hi)) + 12
    tails = []
    for s in chart.series:
        drawn = [p for p in s.points if chart.drawn(p)]
        if drawn:
            tails.append((s, drawn[-1]))
    named = len(tails) > 1
    labels = [f"{chart.show(p[1])}  {s.name}" if named else chart.show(p[1]) for s, p in tails]
    right = min(max(map(width_of, labels)) + 14, width * 0.42)
    x, y = scale(times[0], times[-1], left, width - right), scale(y_hi, y_lo, top, base)
    # Range frame: the axes span the data, and their ends are the lowest and highest values.
    body = [line(left - 8, y(hi), left - 8, y(lo), "axis"), line(x(times[0]), base + 10, x(times[-1]), base + 10, "axis")]
    for value in (lo, hi):
        body.append(text(left - 13, y(value) + 5, chart.show(value), "ink", "end"))
    for value in ticks(lo, hi):
        if min(abs(y(value) - y(lo)), abs(y(value) - y(hi))) > 18:
            body += [text(left - 13, y(value) + 5, fmt(value), "mute", "end"), line(left - 8, y(value), left - 4, y(value), "axis")]
    body += time_axis(chart, x, base + 29, width)
    for value, label in caps:
        # The label goes to whichever end of the line the data stays clear of.
        third = (times[-1] - times[0]) / 3
        clear = {side: min((abs(y(p[1]) - y(value)) for s in chart.series for p in s.points
                            if chart.drawn(p) and (when(p[0]) < times[0] + third if side == "start" else when(p[0]) > times[-1] - third)),
                           default=math.inf) for side in ("start", "end")}
        side = max(clear, key=clear.get)
        body += [line(left, y(value), width - right, y(value), "limit"),
                 text(left + 2 if side == "start" else width - right - 9, y(value) - 6 if y(value) > 24 else y(value) + 17,
                      label, "mute halo", side)]
    for s in sorted(chart.series, key=lambda s: s.emphasis):
        body.append(path(chart, s, x, y, tone(s) or ("hi" if not named else "")))
    spots = [y(p[1]) for _, p in tails]
    for (s, p), label, spot, at in zip(tails, labels, spots, spread(spots, 18, top, base)):
        cx = x(when(p[0]))
        cls = tone(s) or ("hi" if not named else "")
        body.append(dot(cx, spot, 3.5, "" if chart.solid(p) else "open", cls))
        if abs(at - spot) > 3:
            body.append(line(cx + 5, spot, cx + 11, at, "leader"))
        body.append(text(cx + 13, at + 5, label, tone(s) or "ink"))
    if len(tails) == 1 and len(caps) == 1 and caps[0][0] > 0:  # one line against one level: say how far apart they end
        cx, end, level = x(when(tails[0][1][0])), y(tails[0][1][1]), y(caps[0][0])
        apart = tails[0][1][1] / caps[0][0] - 1
        if abs(end - level) > 60:
            body += [line(cx, end + (6 if end < level else -6), cx, level, "apart"),
                     text(cx - 9, (end + level) / 2 + 5, f"{abs(apart) * 100:.0f}% {'above' if apart > 0 else 'below'}", "hi halo", "end")]
    reach = max(3, min(12, (width - left - right) / max(1, len(times) - 1) / 2))
    for s in chart.series:
        for p in s.points:
            if chart.drawn(p):
                mark = "" if chart.solid(p) else dot(x(when(p[0])), y(p[1]), 3.5, "open", tone(s))
                name = f"{s.name}, " if named else ""
                body.append(hot(x(when(p[0])), y(p[1]), f"{name}{p[0]}: {chart.show(p[1])}", width, mark, reach))
    return width, height, body


def time_axis(chart, x, y, width):
    periods = chart.periods
    first, last = periods[0], periods[-1]
    out = [text(x(when(first)), y, first, "ink", "middle"), text(x(when(last)), y, last, "ink", "middle")]
    taken = [x(when(first)), x(when(last))]
    room = width_of(last) + 16
    years = [p for p in periods if when(p) == int(when(p))]
    every = next((n for n in (1, 2, 5, 10, 20, 50, 100)
                  if len(years) < 2 or n * abs(x(1) - x(0)) >= room), 100)
    for period in years:
        at = x(when(period))
        if int(when(period)) % every == 0 and all(abs(at - t) >= room for t in taken):
            out.append(text(at, y, period, "mute", "middle"))
            taken.append(at)
    return out


def draw_multiples(chart, width):
    columns = min(len(chart.series), 4 if width == WIDE else 2)
    gutter, panel_height, head = 26, 96, 24
    panel = (width - gutter * (columns - 1)) / columns
    found = values(chart)
    lo, hi = min(found), max(found)
    times = [when(p) for p in chart.periods]
    body = []
    for n, series in enumerate(chart.series):
        left, top = (n % columns) * (panel + gutter), (n // columns) * (panel_height + head + 26)
        last = next((p for p in reversed(series.points) if chart.drawn(p)), None)
        tail = width_of(chart.show(last[1])) + 9 if last else 0
        x, y = scale(times[0], times[-1], left + 2, left + panel - tail), scale(hi, lo, top + head + 6, top + head + panel_height - 6)
        if series.emphasis:
            body.append(wash(left - 8, top - 2, panel + 16, panel_height + head + 2))
        body.append(text(left, top + 15, series.name, tone(series) or "ink"))
        for other in chart.series:
            if other is not series:
                body.append(path(chart, other, x, y, "ghost"))
        body.append(path(chart, series, x, y, tone(series) or "strong"))
        if last is None:
            body.append(text(left, top + head + 40, "not verified", "mute halo"))
            continue
        cx, cy = x(when(last[0])), y(last[1])
        body.append(dot(cx, cy, 3, "" if chart.solid(last) else "open", tone(series)))
        body.append(text(cx + 7, cy + 5, chart.show(last[1]), f"{tone(series) or 'ink'} halo"))
        for p in series.points:
            if chart.drawn(p):
                mark = "" if chart.solid(p) else dot(x(when(p[0])), y(p[1]), 3, "open", tone(series))
                reach = max(3, min(12, panel / len(times) / 2))
                body.append(hot(x(when(p[0])), y(p[1]), f"{p[0]}: {chart.show(p[1])}", width, mark, reach))
        if n < columns:
            base = top + head + panel_height + 14
            body += [text(x(times[0]), base, chart.periods[0], "mute"), text(x(times[-1]), base, chart.periods[-1], "mute", "middle")]
    lines = math.ceil(len(chart.series) / columns)
    return width, lines * (panel_height + head + 26) - (20 if lines > 1 else 0), body


def turns(chart, series):
    """The highest and lowest value of a series, where they fall between its first and last point."""
    points = [p for p in series.points if chart.drawn(p)]
    if len(points) < 3:
        return None, None
    ends = {points[0][1], points[-1][1]}
    high, low = max(points, key=lambda p: p[1]), min(points, key=lambda p: p[1])
    return (high if high[1] not in ends else None), (low if low[1] not in ends else None)


def draw_sparklines(chart, width):
    """A table row per series: first value, shape, last value, change. Each line has its own scale.
    An emphasised row also prints its peak and trough, since the title is usually about one of them."""
    wide = width == WIDE
    periods = chart.periods
    figures = max(width_of(chart.show(v)) for v in values(chart)) + 6
    names = min(max(width_of(s.name) for s in chart.series) + 16, width * 0.36)
    change_width = figures + 26 if wide else 0
    start, stop = names + figures + 14, width - figures - change_width - 14
    step, top = 32, 30
    body = [text(names + figures, 15, periods[0], "mute", "end"), text(width - change_width, 15, periods[-1], "mute", "end")]
    if wide:
        body.append(text(width, 15, "change", "mute", "end"))
    body.append(line(0, 22, width, 22, "guide"))
    times = [when(p) for p in periods]
    at = top
    for series in chart.series:
        high, low = turns(chart, series) if series.emphasis else (None, None)
        above, below = (14 if high else 0), (14 if low else 0)
        mid, row = at + above + step / 2, step + above + below
        cls = tone(series) or "ink"
        have = {p[0]: p for p in series.points if chart.drawn(p)}
        if series.emphasis:
            body.insert(0, wash(0, at + 1, width, row - 2))
        at += row
        body.append(text(0, mid + 5, series.name, cls))
        if not have:
            body.append(text(start, mid + 5, "not verified", "mute"))
            continue
        shown = [p[1] for p in have.values()]
        x, y = scale(times[0], times[-1], start, stop), scale(max(shown), min(shown), mid - 10, mid + 10)
        first, last = have.get(periods[0]), have.get(periods[-1])
        body.append(text(names + figures, mid + 5, chart.show(first[1]) if first else "none", "mute", "end"))
        body.append(path(chart, series, x, y, tone(series)))
        for p in have.values():
            mark = "" if chart.solid(p) else dot(x(when(p[0])), y(p[1]), 2.5, "open", tone(series))
            reach = max(3, min(12, (stop - start) / len(times) / 2))
            body.append(hot(x(when(p[0])), y(p[1]), f"{p[0]}: {chart.show(p[1])}", width, mark, reach))
        for p, dy in ((high, -7), (low, 16)):
            if p:
                label = f"{p[0]}: {chart.show(p[1])}"
                half, cx = width_of(label) / 2, x(when(p[0]))
                body += [dot(cx, y(p[1]), 3, "" if chart.solid(p) else "open", "hi"),
                         text(min(max(cx, start + half), stop - half), y(p[1]) + dy, label, "hi small", "middle")]
        if last:
            body.append(dot(x(times[-1]), y(last[1]), 3, "" if chart.solid(last) else "open", tone(series)))
        body.append(text(width - change_width, mid + 5, chart.show(last[1]) if last else "none", cls, "end"))
        if wide and first and last:
            places = max(len(shortlist.fmt(p[1]).partition(".")[2]) for p in (first, last))
            moved = round(last[1] - first[1], places)
            body.append(text(width, mid + 5, ("+" if moved > 0 else "") + chart.show(moved), cls, "end"))
    return width, at, body


def draw_strip(chart, width):
    """Every value on one line, stacked where they would coincide; the horizontal position is exact."""
    points = sorted(((s.points[0], s) for s in chart.series if chart.drawn(s.points[0])), key=lambda e: e[0][1])
    lo, hi = points[0][0][1], points[-1][0][1]
    x = scale(lo, hi, 8, width - 8)
    placed = []
    for point, series in points:
        cx, level = x(point[1]), 0
        while any(abs(cx - px) < 10 and level == pl for px, pl, _, _ in placed):
            level += 1
        placed.append((cx, level, point, series))
    named = [e for e in placed if e[3].emphasis]
    base = 20 * len(named) + 16 + 10 * max(level for _, level, _, _ in placed) + 12
    middle = statistics.median(p[1] for p, _ in points)
    body = [line(x(lo), base + 10, x(hi), base + 10, "axis"), line(x(middle), base + 6, x(middle), base + 20, "strong")]
    for n, (cx, level, point, series) in enumerate(named):
        label = f"{series.name} {chart.show(point[1])}"
        half, ly = width_of(label) / 2, 14 + 20 * n
        body += [line(cx, ly + 4, cx, base - 10 * level - 6, "leader"),
                 text(min(max(cx, half), width - half), ly, label, "hi halo", "middle")]
    for cx, level, point, series in placed:
        mark = dot(cx, base - 10 * level, 4.5, "" if chart.solid(point) else "open", tone(series))
        body.append(hot(cx, base - 10 * level, f"{series.name}: {chart.show(point[1])}", width, mark, 6))
    ends = [f"{points[0][1].name} {chart.show(lo)}", f"{points[-1][1].name} {chart.show(hi)}"]
    label = f"median {fmt(round(middle, 6))}"
    half = width_of(label) / 2
    clear = x(middle) - half > width_of(ends[0]) + 10 and x(middle) + half < width - width_of(ends[1]) - 10
    body += [text(0, base + 34, ends[0], "ink"), text(width, base + 34, ends[1], "ink", "end"),
             text(min(max(x(middle), half), width - half), base + (34 if clear else 54), label, "mute", "middle")]
    return width, base + (40 if clear else 60), body


def draw_scatter(chart, width):
    points = plotted(chart)
    ys, xs = [s.points[0][1] for s in points], [s.against[0] for s in points]
    height = 380 if width == WIDE else 330
    left, top, base = max(width_of(chart.show(v)) for v in (min(ys), max(ys))) + 14, 14, height - 50
    x, y = scale(min(xs), max(xs), left + 8, width - 12), scale(max(ys), min(ys), top + 6, base - 6)
    body = [line(left - 6, y(max(ys)), left - 6, y(min(ys)), "axis"), line(x(min(xs)), base + 8, x(max(xs)), base + 8, "axis"),
            text(left - 11, y(max(ys)) + 5, chart.show(max(ys)), "ink", "end"), text(left - 11, y(min(ys)) + 5, chart.show(min(ys)), "ink", "end"),
            text(x(min(xs)), base + 26, fmt(min(xs)), "ink"), text(x(max(xs)), base + 26, fmt(max(xs)), "ink", "end"),
            text((left + width) / 2, height - 4, chart.against, "mute", "middle")]
    for value in ticks(min(ys), max(ys)):
        if min(abs(y(value) - y(v)) for v in (min(ys), max(ys))) > 18:
            body += [text(left - 11, y(value) + 5, fmt(value), "mute", "end"), line(left - 6, y(value), left - 2, y(value), "axis")]
    for value in ticks(min(xs), max(xs)):
        if x(value) - x(min(xs)) > width_of(fmt(min(xs))) + 26 and x(max(xs)) - x(value) > width_of(fmt(max(xs))) + 26:
            body += [text(x(value), base + 26, fmt(value), "mute", "middle"), line(x(value), base + 8, x(value), base + 4, "axis")]
    for s in sorted(points, key=lambda s: s.emphasis):
        cx, cy, sure = x(s.against[0]), y(s.points[0][1]), chart.solid(s.points[0]) and chart.solid((None, *s.against))
        mark = dot(cx, cy, 4.5, "" if sure else "open", tone(s))
        body.append(hot(cx, cy, f"{s.name}: {fmt(s.against[0])}, {chart.show(s.points[0][1])}", width, mark))
    for s in points:
        if s.emphasis:
            cx, cy = x(s.against[0]), y(s.points[0][1])
            flip = cx + 10 + width_of(s.name) > width
            body.append(text(cx + (-9 if flip else 9), cy + 5, s.name, "hi halo", "end" if flip else "start"))
    return width, height, body


def draw_shares(chart, width):
    """Proportions on one aligned scale, with the count beside every name."""
    shades = iter(("s1", "s2", "s3", "s4", "s5"))
    fill = {part: "hi" if part == chart.highlight else next(shades) for part in chart.parts}
    body, x, y = [], 0, 14
    for part in chart.parts:  # legend, wrapped
        need = width_of(part) + 34
        if x and x + need > width:
            x, y = 0, y + 22
        body += [f'<rect class="part-{fill[part]}" x="{x:.1f}" y="{y - 11}" width="12" height="12"/>', text(x + 18, y, part, "ink")]
        x += need
    top = y + 18
    for n, series in enumerate(chart.series):
        total = series.total
        base = top + n * 58
        body.append(text(0, base + 14, f"{series.name}, {fmt(total)}", tone(series) or "ink"))
        at = 0.0
        for part, count, _ in series.points:
            size = count / total * width
            if count:
                share = f"{count / total * 100:.0f}%"
                body.append(f'<g class="hot"><rect class="part-{fill[part]}" x="{at:.1f}" y="{base + 22}" width="{max(size - 2, 1):.1f}" height="22"/>')
                if size > width_of(share) + 14:
                    body.append(text(at + 7, base + 38, share, "on-dark" if fill[part] in ("hi", "s1", "s2") else "ink"))
                label = f"{part}: {fmt(count)} ({share})"
                half = width_of(label) / 2
                body.append(f'<g class="tip">{text(min(max(at + size / 2, half), width - half), base + 14, label, "halo", "middle")}</g></g>')
            at += size
    return width, top + 58 * len(chart.series) - 10, body


def luminance(rgb):
    return sum(k * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
               for k, c in zip((0.2126, 0.7152, 0.0722), (c / 255 for c in rgb)))


def ink_on(rgb):
    """Class for a label on a coloured tile: white, the page's ink, or black where neither reaches 4.5:1."""
    behind = luminance(rgb)
    if 1.05 / (behind + 0.05) >= 4.5:
        return "on-dark"
    return "ink" if (behind + 0.05) / (luminance((0x1A, 0x1A, 0x1A)) + 0.05) >= 4.5 else "on-mid"


def draw_tiles(chart, width):
    """Equal squares placed like a map, so a large country gets no extra ink."""
    have = {s.place: s for s in chart.series}
    columns = [EUROPE[p][0] for p in have]
    rows = sorted({EUROPE[p][1] for p in have})  # rows nobody uses close up
    size = min(width / (max(columns) - min(columns) + 1), 62)
    found = values(chart)
    place = scale(min(found), max(found), 0, 1)
    body = []
    for code, series in have.items():
        cx, cy = (EUROPE[code][0] - min(columns)) * size, rows.index(EUROPE[code][1]) * size
        point = series.points[0]
        known = chart.drawn(point)
        weight = place(point[1]) if known else 0
        rgb = [round(a + (b - a) * weight) for a, b in ((0xF3, 0x93), (0xE8, 0x2C), (0xDC, 0x24))]
        shade = "#" + "".join(f"{c:02x}" for c in rgb)
        ink = ink_on(rgb) if known else "ink"
        mark = (f'<rect class="tile{" picked" if series.emphasis else ""}" x="{cx + 1:.1f}" y="{cy + 1:.1f}" width="{size - 2:.1f}" height="{size - 2:.1f}" '
                f'style="fill:{shade if known else "none"}"/>')
        shown = chart.show(point[1]) + ("" if chart.solid(point) else "?") if known else "none"
        body.append(f"{mark}{text(cx + size / 2, cy + size / 2 - 3, code, ink, 'middle')}"
                    f"{text(cx + size / 2, cy + size / 2 + 13, shown, ink + ' small', 'middle')}")
    return width, len(rows) * size + 2, body


DRAW = {"dots": draw_dots, "bars": draw_dots, "shares": draw_shares, "slope": draw_slope, "trend": draw_trend,
        "multiples": draw_multiples, "sparklines": draw_sparklines, "strip": draw_strip, "scatter": draw_scatter,
        "tiles": draw_tiles}


# --- caption and table ---------------------------------------------------------

def reading(chart):
    """What the reader needs to decode the chart, generated so it cannot drift from the marks."""
    out = []
    found = values(chart)
    if chart.form == "multiples":
        out.append(f"All panels share one scale, {chart.show(min(found))} to {chart.show(max(found))}; the faint lines are the other panels.")
    if chart.form == "dots" and len(chart.periods) == 2:
        out.append(f"Open dot {chart.periods[0]}, filled dot {chart.periods[1]}.")
    if chart.form == "trend":
        out.append(f"The vertical axis runs from {chart.show(min(found))} to {chart.show(max(found))}, not from zero." if min(found) > 0 else "")
    if chart.form == "sparklines":
        out.append("Each line has its own scale: compare the shapes, and take the sizes from the numbers.")
    if chart.form == "shares":
        out.append("Each bar is the whole of the figure beside its name; percentages are rounded.")
    if chart.form == "tiles":
        out.append("Every country has the same area; a darker tile is a higher value.")
    if chart.form == "strip":
        out.append("Each dot is one row of the data; dots that would overlap are stacked.")
    if chart.form == "scatter":
        out.append("The axes span the data and do not start at zero. A pattern here is an association; it does not show a cause.")
    if any(s.interval for s in chart.series):
        out.append(f"The line through a dot is its {chart.interval}.")
    used = {chart.status.get(p[2]) for s in chart.series for p in s.points if p[1] is not None}
    if chart.form == "scatter":
        used |= {chart.status.get(s.against[1]) for s in chart.series}
    if chart.form == "tiles" and used & {"inference", "conflicting"}:
        out.append("A question mark flags an inferred or disputed value.")
    elif used & {"inference", "conflicting"} and not (chart.form == "dots" and len(chart.periods) == 2):
        out.append("Open marks are inferred or disputed values.")
    lost = []
    if chart.form == "scatter":
        lost = [s.name for s in chart.series if s not in plotted(chart)]
        if lost:
            out.append(f"Left out for lack of a verified pair of values: {', '.join(lost)}.")
            lost = []
    elif chart.form == "strip" or chart.form in PATHS or chart.form == "slope":  # the others mark a gap in place
        for s in chart.series:
            have = {p[0] for p in s.points if chart.drawn(p)}
            lost += [f"{s.name} {period}" for period in chart.periods if period not in have]
    if lost:
        out.append(f"No verified value for {', '.join(lost[:6])}{f' and {len(lost) - 6} more' if len(lost) > 6 else ''}; the gap is left open.")
    return " ".join(filter(None, out))


def table(chart):
    periods = chart.periods
    cells = {(s.name, p[0]): p for s in chart.series for p in s.points}

    def cell(name, period):
        point = cells.get((name, period))
        if not point or point[1] is None:
            return "<td>no value</td>"
        status = chart.status[point[2]]
        return f"<td>{chart.show(point[1])}{'' if status == 'supported' else f' ({status})'}</td>"

    names = [s.name for s in chart.series]
    if chart.form == "scatter":
        def horizontal(s):
            status = chart.status.get(s.against[1])
            return "<td>no value</td>" if s.against[0] is None else f"<td>{fmt(s.against[0])}{'' if status == 'supported' else f' ({status})'}</td>"
        head = [chart.against, chart.unit]
        rows = [(s.name, horizontal(s) + cell(s.name, periods[0])) for s in chart.series]
    elif any(s.interval for s in chart.series):
        head = [periods[0], "from", "to"]
        rows = [(s.name, cell(s.name, periods[0]) + "".join(f"<td>{chart.show(b)}</td>" for b in s.interval or ())) for s in chart.series]
    elif len(periods) > len(names):
        head, rows = names, [(p, "".join(cell(n, p) for n in names)) for p in periods]
    else:
        head, rows = periods, [(n, "".join(cell(n, p) for p in periods)) for n in names]
    top = "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = "".join(f'<tr><th scope="row">{escape(h)}</th>{r}</tr>' for h, r in rows)
    return (f'<details class="data"><summary>Numbers</summary><div class="scroll"><table><thead><tr><td></td>{top}</tr></thead>'
            f"<tbody>{body}</tbody></table></div></details>")


def figure(chart, label, refs="", *, lead=False):
    """A lead figure sits in half the page, so it is drawn once, at the narrow width."""
    sizes = ((NARROW, ""),) if lead else ((WIDE, "wide"), (NARROW, "narrow"))
    drawn = "".join(svg(chart, *DRAW[chart.form](chart, w), cls) for w, cls in sizes)
    caption = (" ".join(filter(None, (escape(chart.note), escape(reading(chart))))) + refs).lstrip()
    return (f'<figure id="fig-{chart.id}"><figcaption><b>{escape(chart.title)}</b><span class="unit">{escape(label)}'
            f'{escape(chart.unit)}</span></figcaption>{drawn}'
            + (f'<p class="reading-note">{caption}</p>' if caption else "") + f"{table(chart)}</figure>")

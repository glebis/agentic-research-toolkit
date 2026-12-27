import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import charts, findings, report, shortlist  # noqa: E402

PILOT = ROOT / "examples" / "search-api-shortlist"
DATA = {"a": [("2021", 10.5), ("2023", 12), ("2025", 20)], "b": [("2021", 5), ("2023", 7.5), ("2025", 9)]}


def book(**status):
    def claim(cid, values):
        row = {"source_id": "s", "locator": f"row {cid}", "value": "; ".join(f"{p}: {v}" for p, v in values)}
        return {"id": cid, "statement": f"Series {cid}", "status": status.get(cid, "supported"), "note": "why", "evidence": [row]}
    return {"schema_version": 1, "question": "q", "decision_claim_ids": ["a"],
            "sources": [{"id": "s", "title": "S", "url": "https://example.org/", "checked_on": "2026-12-01",
                         "status": "read", "route": "api"}],
            "claims": [claim(k, v) for k, v in DATA.items()]}


def claims(**status):
    return {c["id"]: c for c in book(**status)["claims"]}


def spec(form="trend", periods=("2021", "2023", "2025"), **extra):
    series = [{"name": n.upper(), "claim": n, "points": [{"period": p, "value": v} for p, v in rows if p in periods]}
              for n, rows in DATA.items()]
    return {"id": "c", "form": form, "title": "A chart", "unit": "Percent", "series": series, **extra}


def doc(*specs):
    return {"schema": findings.SCHEMA, "title": "T", "question": "Q", "scope": "S", "date": "2026-12-01", "answer": "Yes.",
            "ledger": book(), "sections": [{"heading": "H", "text": "Prose.", "claims": ["b"], "charts": list(specs)}]}


def marks(chart, tag, cls):
    root = ET.fromstring(charts.svg(chart, *charts.DRAW[chart.form](chart, charts.WIDE), "wide"))
    return [e for e in root.iter(tag) if cls in e.get("class", "").split()]


class ChartRules(unittest.TestCase):
    def test_every_form_is_well_formed_and_inside_its_frame(self):
        for form, periods in (("dots", ["2025"]), ("dots", ["2021", "2025"]), ("slope", ["2021", "2025"]),
                              ("trend", ["2021", "2023", "2025"]), ("multiples", ["2021", "2023", "2025"]),
                              ("sparklines", ["2021", "2023", "2025"]), ("bars", ["2025"])):
            chart = charts.load(spec(form, periods), claims())
            ET.fromstring(charts.figure(chart, "Figure 1. "))
            for width in (charts.WIDE, charts.NARROW):
                _, height, body = charts.DRAW[form](chart, width)
                for x, y in re.findall(r'<text class="[^"]*" x="([-\d.]+)" y="([-\d.]+)"', "".join(body)):
                    self.assertTrue(0 <= float(x) <= width and 0 <= float(y) <= height, (form, width, x, y))

    def test_value_needs_a_known_claim(self):
        raw = spec()
        del raw["series"][0]["claim"]
        with self.assertRaisesRegex(ValueError, "needs a claim"):
            charts.load(raw, claims())
        raw["series"][0]["claim"] = "zzz"
        with self.assertRaisesRegex(ValueError, "unknown claim"):
            charts.load(raw, claims())

    def test_wrong_and_swapped_values_warn(self):
        self.assertEqual(charts.load(spec(), claims()).warnings, [])
        raw = spec()
        raw["series"][0]["points"][0]["value"] = 11.5
        self.assertIn("never states 11.5", charts.load(raw, claims()).warnings[0])
        raw = spec()
        first, second = raw["series"][0]["points"][:2]
        first["value"], second["value"] = second["value"], first["value"]
        self.assertEqual(len(charts.load(raw, claims()).warnings), 2)

    def test_missing_value_is_a_gap_and_never_zero(self):
        for drop in (False, True):  # an explicit null, and a period only other series report
            raw = spec()
            if drop:
                del raw["series"][0]["points"][1]
            else:
                raw["series"][0]["points"][1]["value"] = None
            chart = charts.load(raw, claims())
            self.assertEqual([len(r) for r in charts.runs(chart, chart.series[0])], [1, 1])
            self.assertEqual(len(marks(chart, "polyline", "line")), 1)
            self.assertIn("No verified value for A 2023", charts.reading(chart))
            self.assertIn("no value", charts.table(chart))

    def test_unverified_is_not_drawn_and_inference_is_hollow(self):
        chart = charts.load(spec("dots", ["2025"]), claims(b="unverified"))
        self.assertEqual(len(marks(chart, "circle", "dot")), 1)
        self.assertIn("not verified", charts.figure(chart, ""))
        self.assertIn("(unverified)", charts.table(chart))
        chart = charts.load(spec("dots", ["2025"]), claims(b="inference"))
        self.assertEqual(len(marks(chart, "circle", "open")), 1)
        self.assertIn("Open marks", charts.reading(chart))
        with self.assertRaisesRegex(ValueError, "no verified value"):
            charts.load(spec(), claims(a="unverified", b="unverified"))

    def test_form_must_fit_the_periods(self):
        for form, periods in (("slope", ["2021"]), ("trend", ["2021", "2025"]), ("dots", ["2021", "2023", "2025"])):
            with self.assertRaises(ValueError):
                charts.load(spec(form, periods), claims())

    def test_periods(self):
        self.assertEqual([charts.when(p) for p in ("2024", "2024-S2", "2024-Q2", "2024-07")], [2024, 2024.5, 2024.25, 2024.5])
        for bad in ("24", "2024-13", "2024-02-30", "2024-Q5", True):
            with self.assertRaises(ValueError):
                charts.when(bad)
        raw = spec()
        raw["series"][0]["points"][0]["period"] = "2021-S1"
        with self.assertRaisesRegex(ValueError, "one period format"):
            charts.load(raw, claims())

    def test_shares_need_every_part_and_a_matching_total(self):
        def shares(**row):
            points = [{"part": "Yes", "value": 30}, {"part": "No", "value": 10}]
            return {"id": "c", "form": "shares", "title": "T", "unit": "Answers", "parts": ["Yes", "No"],
                    "series": [{"name": "All", "claim": "a", "total": 40, "points": points, **row}]}
        known = {"a": {"statement": "Yes: 30; No: 10", "status": "supported", "evidence": []}}
        chart = charts.load(shares(), known)
        self.assertEqual(chart.warnings, [])
        self.assertIn("Yes: 30 (75%)", charts.figure(chart, ""))
        for bad in ({"total": 41}, {"points": [{"part": "Yes", "value": 40}]},
                    {"points": [{"part": "Yes", "value": 50}, {"part": "No", "value": -10}]}):
            with self.assertRaises(ValueError):
                charts.load(shares(**bad), known)

    def many(self, form, **row):
        known = {f"k{n}": {"statement": f"2025: {n}; against {n * 2}", "status": "supported", "evidence": []} for n in range(1, 7)}
        series = [{"name": f"S{n}", "claim": f"k{n}", "points": [{"period": "2025", "value": n, **row}]} for n in range(1, 7)]
        return {"id": "c", "form": form, "title": "T", "unit": "U", "series": series}, known

    def test_strip_shows_every_value_and_refuses_a_handful(self):
        raw, known = self.many("strip")
        self.assertEqual(len(marks(charts.load(raw, known), "g", "hot")), 6)
        self.assertIn("median 3.5", charts.figure(charts.load(raw, known), ""))
        raw["series"] = raw["series"][:4]
        with self.assertRaisesRegex(ValueError, "at least five"):
            charts.load(raw, known)

    def test_scatter_needs_both_coordinates(self):
        raw, known = self.many("scatter")
        raw["against"] = "Doubles"
        for n, row in enumerate(raw["series"], start=1):
            row["points"][0]["against"] = n * 2
        self.assertEqual(charts.load(raw, known).warnings, [])
        raw["series"][0]["points"][0]["against"] = None
        chart = charts.load(raw, known)
        self.assertEqual(len(marks(chart, "g", "hot")), 5)
        self.assertIn("Left out for lack of a verified pair of values: S1", charts.reading(chart))

    def test_tiles_need_known_places(self):
        raw, known = self.many("tiles")
        with self.assertRaisesRegex(ValueError, "place must be"):
            charts.load(raw, known)
        for row, place in zip(raw["series"], charts.EUROPE):
            row["place"] = place
        self.assertEqual(len(marks(charts.load(raw, known), "rect", "tile")), 6)
        self.assertEqual(len(set(charts.EUROPE.values())), len(charts.EUROPE))

    def test_an_emphasised_dot_row_prints_the_value_it_moved_from(self):
        raw = spec("dots", ("2021", "2025"))
        raw["series"][0]["emphasis"] = True
        self.assertIn("10.5", [e.text for e in marks(charts.load(raw, claims()), "text", "hi")])

    def test_tile_labels_stay_readable_on_every_shade(self):
        inks = {"on-dark": (255, 255, 255), "ink": (26, 26, 26), "on-mid": (0, 0, 0)}
        used = set()
        for n in range(101):
            rgb = [round(a + (b - a) * n / 100) for a, b in ((0xF3, 0x93), (0xE8, 0x2C), (0xDC, 0x24))]
            name = charts.ink_on(rgb)
            low, high = sorted((charts.luminance(rgb), charts.luminance(inks[name])))
            self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5, (n, name))
            used.add(name)
        self.assertEqual(used, set(inks))

    def test_sparklines_print_the_turning_point_of_an_emphasised_row(self):
        raw = {"id": "c", "form": "sparklines", "title": "B slipped at the end", "unit": "Percent", "series": [
            {"name": n, "claim": n, "emphasis": n == "b", "points": [{"period": p, "value": v} for p, v in rows]}
            for n, rows in (("a", [("2021", 1), ("2023", 9), ("2025", 8)]), ("b", [("2021", 2), ("2023", 7), ("2025", 6)]))]}
        known = {c: {"id": c, "statement": c, "status": "supported", "evidence": [{"source_id": "s", "value": v}]}
                 for c, v in (("a", "2021: 1; 2023: 9; 2025: 8"), ("b", "2021: 2; 2023: 7; 2025: 6"))}
        chart = charts.load(raw, known)
        self.assertEqual([e.text for e in marks(chart, "text", "hi") if e.text.startswith("20")], ["2023: 7"])
        self.assertEqual(charts.turns(chart, chart.series[0])[1], None)

    def test_interval_must_be_named_and_contain_its_value(self):
        raw = spec("dots", ["2025"], interval="95% confidence interval")
        raw["series"][0]["points"][0].update(low=10.5, high=20)
        chart = charts.load(raw, claims())
        self.assertIn("95% confidence interval", charts.reading(chart))
        raw["series"][0]["points"][0].update(high=12)
        with self.assertRaisesRegex(ValueError, "contain its value"):
            charts.load(raw, claims())
        del raw["interval"]
        with self.assertRaisesRegex(ValueError, "kind named"):
            charts.load(raw, claims())

    def test_ordered_rows_keep_their_order(self):
        for ordered, expected in ((False, ["A", "B"]), (True, ["B", "A"])):
            raw = spec("bars", ["2025"], ordered=ordered)
            raw["series"].reverse()
            html = charts.figure(charts.load(raw, claims()), "")
            self.assertEqual(re.findall(r">([AB])</text>", html)[:2], expected)

    def test_labels_keep_their_distance(self):
        placed = charts.spread([10, 11, 12, 100], 18, 0, 100)
        self.assertTrue(all(b - a >= 18 for a, b in zip(placed, placed[1:])))
        self.assertLessEqual(placed[-1], 100)


class FindingsReport(unittest.TestCase):
    def test_renders_sources_checks_and_figure_numbers(self):
        html = report.render(findings.build(doc(spec(), spec("slope", ["2021", "2025"], id="d"))))
        for expected in ("Figure 1. ", "Figure 2. ", 'id="fig-c"', "Two claims from one source, all supported.", 'href="#src-1"', ">Answer<"):
            self.assertIn(expected, html)
        self.assertNotIn("${", html)
        self.assertNotIn("<script", html)

    def test_chart_warning_reaches_the_reader(self):
        raw = spec()
        raw["series"][0]["points"][0]["value"] = 11.5
        self.assertIn("never states 11.5", report.render(findings.build(doc(raw))))

    def test_text_is_escaped(self):
        raw = spec()
        raw["title"] = raw["series"][0]["name"] = '<script>"x'
        self.assertNotIn("<script", report.render(findings.build(doc(raw))))

    def test_guards(self):
        with self.assertRaisesRegex(ValueError, "tufte"):
            report.render(findings.build(doc(spec())), "swiss")
        with self.assertRaisesRegex(ValueError, "duplicate chart"):
            findings.build(doc(spec(), spec()))
        bare = doc()
        del bare["sections"][0]["claims"]
        with self.assertRaisesRegex(ValueError, "without a cited claim"):
            findings.build(bare)

    def test_answer_and_key_numbers_come_first(self):
        raw = doc(spec(key={"series": "A", "period": "2025", "suffix": "%"}), spec("slope", ["2021", "2025"], id="d"))
        raw["answer"] = "**Go** <now>."
        html = report.render(findings.build(raw))
        self.assertIn("<mark>Go</mark> &lt;now&gt;.", html)
        self.assertIn('<span class="number">20.0%</span><span class="of">A, 2025</span>', html)
        self.assertLess(html.index("<mark>"), html.index("Scope."))
        raw["sections"][0]["charts"][0]["key"].update(unit="/kWh", digits=0, finding="Short <one>")
        html = report.render(findings.build(raw))
        self.assertIn('<span class="number">20%<small>/kWh</small></span>', html)
        self.assertIn('<span class="finding">Short &lt;one&gt;</span>', html)
        for bad in ({"series": "Z"}, {"series": "A", "period": "2022"}, {"value": 3}, {"series": "A", "digits": -1}, {"series": "A", "unit": 5}):
            with self.assertRaises(ValueError):
                findings.build(doc(spec(key=bad)))

    def test_citations_are_plain_numbers_that_name_their_source(self):
        mark = report.cite("src-2", 2, "Source", 'A "quoted" <title>')
        self.assertIn(">2</a>", mark)
        self.assertEqual(mark.count("A &quot;quoted&quot; &lt;title&gt;"), 2)
        for example, style in (("ai-adoption-europe/findings.json", "tufte"), ("search-api-shortlist/shortlist.json", "tufte"),
                               ("search-api-shortlist/shortlist.json", "swiss"), ("search-api-shortlist/shortlist.json", "summary")):
            page = report.render(report.load(ROOT / "examples" / example), style=style)
            self.assertNotRegex(page, r"\[\d+\]</a>")
            targets = re.findall(r'class="cite" href="#([^"]+)"', page)
            self.assertTrue(targets)
            for target in targets:
                self.assertIn(f'id="{target}"', page)

    def test_a_tufte_report_carries_its_fonts(self):
        page = report.render(report.load(ROOT / "examples" / "ai-adoption-europe" / "findings.json"))
        self.assertEqual(page.count("@font-face"), 2)
        self.assertNotRegex(page, r"url\((?!data:)")

    def test_a_lead_figure_stands_beside_the_answer_and_leaves_its_section(self):
        path = ROOT / "examples" / "ai-adoption-europe" / "findings.json"
        doc = report.load(path)
        page = report.render(doc)
        self.assertEqual(page.count('id="fig-map"'), 1)
        self.assertLess(page.index('id="fig-map"'), page.index('class="findings"'))
        self.assertEqual(re.findall(r"Figure (\d)\.", page), [str(n) for n in range(1, len(doc.figures) + 1)])
        raw = json.loads(path.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "lead must be"):
            findings.build({**raw, "lead": "nothing"}, base=path.parent)

    def test_evidence_note_says_who_checked(self):
        base = {"claims": {"supported": 3}, "cited": 3, "premises": 2, "by_person": 0, "by_agent_only": 2, "unreviewed": 0,
                "sources": 1, "sources_read": 1, "warnings": 0, "warning_details": []}
        self.assertIn("a person has yet to confirm them", report.checks_note(base))
        self.assertIn("A person confirmed the two claims", report.checks_note({**base, "by_person": 2, "by_agent_only": 0}))
        self.assertIn("still need a review", report.checks_note({**base, "by_agent_only": 0, "unreviewed": 2}))
        note = report.checks_note({**base, "claims": {"supported": 1, "inference": 2}, "sources": 2,
                                   "warning_details": ["a: decision premise has no human review yet", "c/A 2021: claim a never states 4"]})
        self.assertIn("one supported, two inferred", note)
        self.assertIn("One source could not be read", note)
        self.assertIn("never states 4", note)
        self.assertNotIn("decision premise", note)

    def test_load_picks_the_reader_by_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "findings.json"
            path.write_text(json.dumps(doc(spec())), encoding="utf-8")
            self.assertIsInstance(report.load(path), findings.Findings)
        self.assertIsInstance(report.load(PILOT / "shortlist.json"), shortlist.Shortlist)


class Examples(unittest.TestCase):
    def test_example_findings_render_with_every_number_traced(self):
        paths = sorted((ROOT / "examples").glob("*/findings.json"))
        self.assertTrue(paths)
        used = set()
        for path in paths:
            with self.subTest(path=path.parent.name):
                doc = report.load(path)
                self.assertFalse([w for w in doc.warnings if "never states" in w])
                self.assertNotIn("${", report.render(doc))
                used |= {c.form for s in doc.sections for c in s.charts}
        self.assertEqual(used, set(charts.FORMS))


class ShortlistCharts(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((PILOT / "shortlist.json").read_text(encoding="utf-8"))
        self.data["ledger"] = json.loads((PILOT / "evidence.json").read_text(encoding="utf-8"))

    def test_numeric_limits_are_charted_in_tufte_only(self):
        sl = shortlist.build(self.data)
        html = report.render(sl, "tufte")
        self.assertEqual(html.count("<figure"), 1)  # the yes/no criterion has no chart
        self.assertIn("at least 1,000", html)
        self.assertNotIn("<figure", report.render(sl, "swiss"))

    def test_unverified_candidate_has_no_mark(self):
        entry = next(c for c in self.data["ledger"]["claims"] if c["id"] == "firecrawl-monthly-calls")
        entry.update(status="inference", note="Unclear basis")
        html = report.render(shortlist.build(self.data), "tufte")
        self.assertIn("not verified", html)
        self.assertNotIn("Red marks", html)


if __name__ == "__main__":
    unittest.main()

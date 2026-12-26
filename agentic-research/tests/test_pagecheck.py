import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import pagecheck, shortlist
from agentic_research.cli import main

PAGE = ("<html><head><style>p{width:99px}</style></head><body><script>var price = 77;</script>"
        "<table><tr><td>Team plan</td><td>€1,480 per year</td></tr></table></body></html>")


def ledger(value, saved="page.html"):
    source = {"id": "s1", "url": "https://example.com/pricing", "checked_on": "2026-12-01",
              "status": "read", "route": "browser"}
    if saved:
        source["saved"] = saved
    return {"schema_version": 1, "question": "What does the Team plan cost?", "sources": [source],
            "claims": [{"id": "price", "statement": "The Team plan price", "status": "supported",
                        "evidence": [{"source_id": "s1", "locator": "pricing table", "value": value}]}],
            "decision_claim_ids": []}


class PageCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        (self.dir / "page.html").write_text(PAGE, encoding="utf-8")

    def problems(self, value, **kw):
        return pagecheck.check(ledger(value, **kw), self.dir)[1]

    def test_printed_value_passes(self):
        self.assertEqual(self.problems("€1,480 per year"), [])

    def test_value_that_is_not_printed_is_reported(self):
        self.assertIn("not on the saved page: 1840", self.problems("€1,840 per year")[0])

    def test_scripts_and_styles_do_not_count_as_page_text(self):
        for hidden in ("77", "99"):
            self.assertEqual(len(self.problems(hidden)), 1)

    def test_calculated_value_needs_a_reader(self):
        self.assertIn("check the arithmetic", self.problems("€1,480 = €123.33/month")[0])
        self.assertIn("not on the saved page", self.problems("€1,500 = €125/month")[0])

    def test_missing_copy_is_reported_once(self):
        self.assertEqual(self.problems("€1,480", saved="gone.html"), ["s1: saved copy gone.html is missing"])

    def test_source_without_a_copy_is_named_not_skipped_silently(self):
        checked, problems = pagecheck.check(ledger("€1,840", saved=None), self.dir)
        self.assertEqual((checked, problems), (0, ["1 evidence value not looked up, no saved page for: s1"]))

    def on_page(self, page, value):
        (self.dir / "page.html").write_text(page, encoding="utf-8")
        return self.problems(value)

    def test_opposite_sign_is_reported(self):
        for page, value in (("Growth +15%", "−15%"), ("Growth 15%", "-15%"), ("Growth −15%", "+15%"),
                            ("Growth -15%", "15%"), ("Result -€15", "€15")):
            self.assertIn("opposite sign", self.on_page(page, value)[0], (page, value))
        for page, value in (("Growth −15%", "-15%"), ("Growth – 15%", "15%"), ("Ages 10-15", "15"),
                            ("On 2026-12-15", "15"), ("- 15 seats", "15 seats"), ("Result -€15", "−€15"),
                            ("Seats 10 –15", "15 seats"), ("Year 2025 -15%", "-15%"), ("ar --15", "15")):
            self.assertEqual(self.on_page(page, value), [], (page, value))

    def test_wrong_period_or_currency_is_reported(self):
        for page, value, says in (
                ("€15 per month", "€15 per year", "not with year (the page has month there)"),
                ("€15 per user per month", "€15/year", "the page has month there"),
                ("€15 per month, or €150 per year", "€150 per month", "the page has year there"),
                ("Team plan €15", "€15 per year", "the page never mentions it"),
                ("$15 per month", "€15 per month", "not with EUR (the page has USD there)")):
            self.assertIn(says, " ".join(self.on_page(page, value)), (page, value))

    def test_same_period_in_other_words_passes(self):
        for page, value in (("€15 / mo", "€15 per month"), ("EUR 15 billed monthly", "€15/month"),
                            ("€15 per month, or €150 per year", "€150/year"),
                            ("Price per month. " + "Plans and features. " * 9 + "Team €15", "€15 per month"),
                            ("€15 per user per month", "€15/month"), ("15 euros a month", "€15 per month"),
                            ("Price: 15 dollars", "$15"), ("15 € pro Monat", "€15 per month")):
            self.assertEqual(self.on_page(page, value), [], (page, value))

    def test_pages_folder_matches_source_ids(self):
        (self.dir / "s1.txt").write_text("Team plan 20 EUR", encoding="utf-8")
        checked, problems = pagecheck.check(ledger("20 EUR", saved=None), self.dir, self.dir)
        self.assertEqual((checked, problems), (1, []))


class TranscriptionTests(unittest.TestCase):
    PILOT = ROOT / "examples" / "search-api-shortlist" / "shortlist.json"

    def test_value_changed_to_one_is_reported(self):
        data = json.loads(self.PILOT.read_text(encoding="utf-8"))
        row = next(c for c in data["candidates"] if c["id"] == "tavily")["observations"]["monthly_calls"]
        self.assertEqual(row["value"], 1000)
        self.assertFalse([w for w in shortlist.build(data, self.PILOT.parent).warnings if "never states" in w])
        row["value"] = 1
        self.assertTrue([w for w in shortlist.build(data, self.PILOT.parent).warnings if "never states 1;" in w])

    def test_numbers_are_compared_whole(self):
        def states(text, value, unit="EUR"):
            return shortlist.mentions({"statement": text, "evidence": []}, value, {"unit": unit})
        for text, value in (("1,000 calls", 1000), ("1 000 000 calls", 1000000), ("€2.50", 2.5), ("Free plan", 0),
                            ("One seat", 1), ("Down −5%", -5)):
            self.assertTrue(states(text, value), (text, value))
        for text, value in (("1,000 calls", 1), ("10,000 calls", 1000), ("€12.50", 2.5), ("€20 a month", 0),
                            ("Down −5%", 5)):
            self.assertFalse(states(text, value), (text, value))
        self.assertTrue(states("No setup fee on the €20 plan", 0))
        self.assertTrue(states("One region, up to 5 users", 1))
        self.assertFalse(states("1,000 calls on the free tier", 0))
        self.assertTrue(states("No card needed", 1, "boolean"))


class GateTableTests(unittest.TestCase):
    PILOT = ROOT / "examples" / "search-api-shortlist" / "shortlist.json"

    def run_gate(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(["gate", str(self.PILOT), *map(str, args)])
        return code, out.getvalue()

    def test_written_table_agrees_and_a_changed_verdict_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "verdicts.csv"
            self.assertEqual(self.run_gate("--csv", table)[0], 0)
            rows = table.read_text(encoding="utf-8").splitlines()
            self.assertEqual(rows[0], "name,verdict")
            self.assertEqual(len(rows) - 1, len(json.loads(self.PILOT.read_text())["candidates"]))
            self.assertNotIn("the gate says", self.run_gate("--table", table)[1])
            name, verdict = rows[1].rsplit(",", 1)
            rows[1] = f"{name},{'unknown' if verdict != 'unknown' else 'fits'}"
            table.write_text("\n".join(rows[:-1]) + "\n", encoding="utf-8")
            out = self.run_gate("--table", table)[1]
            self.assertIn("the gate says", out)
            self.assertIn("missing from the table", out)


if __name__ == "__main__":
    unittest.main()

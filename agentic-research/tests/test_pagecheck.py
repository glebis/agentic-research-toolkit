import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import pagecheck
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

    def test_missing_copy_is_reported_and_no_copy_is_skipped(self):
        self.assertIn("is missing", self.problems("€1,480", saved="gone.html")[0])
        self.assertEqual(pagecheck.check(ledger("€1,840", saved=None), self.dir), (0, []))

    def test_pages_folder_matches_source_ids(self):
        (self.dir / "s1.txt").write_text("Team plan 20 EUR", encoding="utf-8")
        checked, problems = pagecheck.check(ledger("20 EUR", saved=None), self.dir, self.dir)
        self.assertEqual((checked, problems), (1, []))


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

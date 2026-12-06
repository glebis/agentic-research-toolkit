import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from agentic_research import claims, cli, ledger  # noqa: E402

TEXT = """# Report

The project has 12,000 GitHub stars and 40% of users stay. It raised $5 million.
The project has 12,000 GitHub stars and 40% of users stay. It raised $5 million.
**March 3, 2025**: Version 2 shipped to everyone.
"We built it in a weekend," Alice Smith said, but later changed.
Bob Jones said: "The rewrite took a full year of work"
See https://example.com/docs, and https://example.com/docs. Also www.example.org/x).
"""


class ClaimsTests(unittest.TestCase):
    def test_skeleton_validates_and_dedupes(self):
        data = claims.skeleton(TEXT, "What happened?")
        ledger.validate(data)
        statements = [c["statement"] for c in data["claims"]]
        self.assertEqual(len(statements), len(set(statements)))
        self.assertTrue(any("12,000 GitHub stars" in s for s in statements))
        self.assertTrue(any(s.startswith("Alice Smith") for s in statements))
        self.assertTrue(any(s.startswith("Bob Jones") for s in statements))
        self.assertTrue(any("Version 2 shipped" in s for s in statements))
        for c in data["claims"]:
            self.assertEqual((c["status"], c["evidence"]), ("unverified", []))
            self.assertEqual(c["note"], "Extracted from the report; not yet checked")
        urls = [s["url"] for s in data["sources"]]
        self.assertEqual(urls, ["https://example.com/docs", "https://www.example.org/x"])
        self.assertTrue(all(s["status"] == "missing" and s["route"] == "imported" for s in data["sources"]))

    def test_no_claims_errors(self):
        with self.assertRaises(ValueError):
            claims.skeleton("Nothing checkable here.", "q")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "r.md", Path(d) / "o.json"
            src.write_text(TEXT, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["claims", str(src), str(out), "--question", "q"]), 0)
            ledger.validate(json.loads(out.read_text()))


if __name__ == "__main__":
    unittest.main()


class GeneralPatternTests(unittest.TestCase):
    """Regression: the fact-checker patterns alone found nothing in a plain audit report."""

    def test_plain_counts_and_yearless_dates(self):
        from agentic_research.claims import extract
        text = ("On November 22, the author of [issue #39](https://github.com/o/r/issues/39) audited "
                "27 references across 24 URLs.\nNothing numeric here.\n")
        statements, urls = extract(text)
        self.assertEqual(len(statements), 1)
        self.assertIn("27 references", statements[0])
        self.assertEqual(urls, ["https://github.com/o/r/issues/39"])

    def test_digits_inside_urls_are_not_claims(self):
        from agentic_research.claims import extract
        statements, _ = extract("See https://example.com/2026/12/06/report-v2 for details.\n")
        self.assertEqual(statements, [])

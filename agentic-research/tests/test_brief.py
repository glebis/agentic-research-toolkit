import copy
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import brief, report, shortlist  # noqa: E402
from agentic_research.cli import main  # noqa: E402

PILOT = ROOT / "examples" / "search-api-shortlist"


class BriefTests(unittest.TestCase):
    def setUp(self):
        self.data = shortlist.read_json(PILOT / "shortlist.json")
        self.data["ledger"] = shortlist.read_json(PILOT / "evidence.json")
        self.brief = self.data["brief"]

    def build(self):
        return shortlist.build(self.data)

    def claim(self, cid):
        return next(c for c in self.data["ledger"]["claims"] if c["id"] == cid)

    def test_example_leads_with_the_ask_and_links_every_reference(self):
        html = brief.render(self.build())
        self.assertLess(html.index(self.brief["ask"]), html.index("<table>"))
        self.assertLess(html.index("<table>"), html.index('id="evidence"'))
        targets = set(re.findall(r'<li id="(claim-\d+)"', html))
        self.assertEqual(len(targets), 6)
        self.assertEqual(set(re.findall(r'href="#(claim-\d+)"', html)), targets)
        self.assertNotIn("Not stated", html)
        self.assertIn("0 of 2 deciding claims confirmed by a person", html)

    def test_brief_leaves_standings_alone(self):
        with_brief = [s.status for s in self.build().standings]
        del self.data["brief"]
        self.assertEqual([s.status for s in self.build().standings], with_brief)

    def test_shortlist_without_brief_still_loads_but_has_no_summary(self):
        del self.data["brief"]
        with self.assertRaisesRegex(ValueError, "no brief"):
            brief.render(self.build())

    def test_required_fields(self):
        for key in ("headline", "ask", "reasons"):
            data = copy.deepcopy(self.data)
            del data["brief"][key]
            with self.subTest(key), self.assertRaisesRegex(ValueError, f"brief.{key} is required"):
                shortlist.build(data)

    def test_reason_must_cite_a_known_claim(self):
        self.brief["reasons"] = ["Everyone uses it."]
        with self.assertRaisesRegex(ValueError, "cite at least one"):
            self.build()
        self.brief["reasons"] = [{"text": "Everyone uses it.", "claims": ["popular"]}]
        with self.assertRaisesRegex(ValueError, "unknown claim 'popular'"):
            self.build()

    def test_malformed_values_are_refused(self):
        for key, value in {"risks": "Terms change", "cost": [3], "unknowns": [{"text": "x", "claims": "exa-no-card"}],
                           "decide_by": "soon", "decider": "", "recommends": "exa", "budget": "none"}.items():
            data = copy.deepcopy(self.data)
            data["brief"][key] = value
            with self.subTest(key), self.assertRaises(ValueError):
                shortlist.build(data)

    def test_missing_cost_is_visible_and_warned(self):
        del self.brief["cost"]
        sl = self.build()
        self.assertIn("brief: cost not stated", sl.warnings)
        self.assertEqual(brief.render(sl).count("Not stated"), 1)

    def test_recommending_an_excluded_candidate_is_flagged_on_the_page(self):
        self.brief["recommends"].append("firecrawl")
        sl = self.build()
        self.assertIn("brief recommends firecrawl, gate excluded", sl.warnings)
        self.assertIn("brief recommends firecrawl, gate excluded", brief.render(sl))
        self.brief["recommends"] = ["bing"]
        with self.assertRaisesRegex(ValueError, "unknown candidate"):
            self.build()

    def test_unsupported_claim_carries_its_status(self):
        self.claim("exa-no-card").update(status="unverified", note="Page not read", evidence=[])
        sl = self.build()
        self.assertIn("brief.reasons: claim exa-no-card is unverified", sl.warnings)
        self.assertIn("brief recommends exa, gate pending", sl.warnings)
        html = brief.render(sl)
        self.assertIn('<span class="mark">unverified</span>', html)
        self.assertIn("Page not read", html)

    def test_decider_deadline_and_escaping(self):
        self.brief.update(decider="CTO <R&D>", decide_by="2027-01-05", ask="Approve <script>alert(1)</script>")
        html = brief.render(self.build())
        self.assertIn("Decision for CTO &lt;R&amp;D&gt;", html)
        self.assertIn("Decide by 5 January 2027", html)
        self.assertNotIn("<script", html)

    def test_review_url_must_be_safe(self):
        self.assertIn('href="review.html"', brief.render(self.build(), "review.html"))
        with self.assertRaisesRegex(ValueError, "review_url"):
            brief.render(self.build(), "javascript:alert(1)")

    def test_only_a_shortlist_without_pictures_makes_a_summary(self):
        findings = report.load(ROOT / "examples" / "electricity-prices-europe" / "findings.json")
        with self.assertRaisesRegex(ValueError, "findings render with"):
            report.render(findings, "summary")
        with self.assertRaisesRegex(ValueError, "takes no pictures"):
            report.render(self.build(), "summary", pics=object())

    def test_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "summary.html"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["report", str(PILOT / "shortlist.json"), str(out), "--style", "summary"]), 0)
            self.assertIn("Decision needed.", out.read_text(encoding="utf-8"))
            del self.data["brief"]
            bare = Path(tmp) / "bare.json"
            bare.write_text(json.dumps(self.data), encoding="utf-8")
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(main(["report", str(bare), str(out), "--style", "summary"]), 1)
            self.assertIn("ar report: this shortlist has no brief", err.getvalue())


if __name__ == "__main__":
    unittest.main()

"""Offline regression for the two pricing responses and the existing verification pipeline."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from test_runs import run_cmd
from agentic_research import gates, runs, shortlist

FIX = Path(__file__).parent / "fixtures" / "openrouter"


class RecoveryTests(unittest.TestCase):
    def replay(self, name):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source = FIX / (name + ".json")
        run = Path(run_cmd("import", source, "--vault", tmp.name, "--adapter", "openrouter-json").strip())
        self.assertEqual(source.read_bytes(), (run / "raw/report.json.raw").read_bytes())
        claims = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
        origins = json.loads((run / "raw/citation-origins.json").read_text())
        self.assertEqual([r["ID"] for r in claims], list(origins))
        self.assertTrue(all(c["status"] == "unverified" for c in runs.build_ledger(run)["claims"]))
        return run, claims, origins

    def test_quick_sections_never_borrow_a_neighbour(self):
        run, rows, origins = self.replay("quick")
        self.assertEqual(len(json.loads((run / "raw/consulted.json").read_text())), 10)
        self.assertEqual(len(rows), 4)
        self.assertEqual(len({o["url"] for o in origins.values()}), 4)
        for row in rows:
            o = origins[row["ID"]]
            self.assertEqual(o["origin"], "section")
            self.assertTrue(row["Claim"].startswith("Tavily:" if "tavily" in o["url"] else "Exa:"))
        self.assertNotIn("Firecrawl", (run / "claims.md").read_text())

    def test_standard_numbered_groups_table_and_quote(self):
        run, rows, origins = self.replay("standard")
        self.assertEqual(len(json.loads((run / "raw/consulted.json").read_text())), 15)
        self.assertEqual(len(rows), 17)
        self.assertEqual(len({o["url"] for o in origins.values()}), 6)
        self.assertEqual({o["origin"] for o in origins.values()}, {"numbered"})
        self.assertIn("Firecrawl: 1,000 credits", rows[2]["Claim"])
        self.assertNotIn("Eligible", rows[2]["Claim"])
        self.assertEqual(rows[3]["Claim"], rows[4]["Claim"])
        self.assertNotEqual(rows[3]["Cites"], rows[4]["Cites"])
        quote, = [r for r in rows if "500 searches" in r["Quote"]]
        self.assertEqual(origins[quote["ID"]]["url"], "https://www.firecrawl.dev/pricing")

    def test_gate_requires_independent_support(self):
        run, rows, _ = self.replay("standard")
        quote, = [r for r in rows if "500 searches" in r["Quote"]]
        value = int(re.search(r"(\d+) searches", quote["Quote"])[1])
        reported = re.search(r"Firecrawl\*\* \| \*\*(\w+)", (run / "report.md").read_text())[1].lower()
        self.assertEqual((value, reported), (500, "eligible"))

        def check():
            book = runs.build_ledger(run)
            claim, = [c for c in book["claims"] if c["id"].endswith(quote["ID"])]
            candidate = dict(id="firecrawl", name="Firecrawl", reported_status=reported,
                             observations={"calls": dict(value=value, claim=claim["id"])})
            return shortlist.build(dict(schema=shortlist.SCHEMA, ledger=book, date="2026-12-21",
                                        title="Search", scope="Free tier", question="At least 1,000?",
                                        decision="Review", candidates=[candidate],
                                        criteria=[dict(id="calls", title="Searches", unit="calls/month", min=1000)]))

        def saved_page(url, out):
            if url != "https://www.firecrawl.dev/pricing":
                return False
            Path(out).write_bytes((FIX / "firecrawl-excerpt.txt").read_bytes())
            return True

        self.assertEqual(check().standings[0].status, gates.PENDING)
        runs.fetch_run(str(run), fetcher=saved_page, pace=0)
        run_cmd("locate", run)
        self.assertIn("quote-located", (run / "claims.md").read_text())
        self.assertEqual(check().standings[0].status, gates.PENDING)
        run_cmd("judge", run, quote["ID"], "supports", "--by", "agent:offline-test")
        sl = check()
        self.assertEqual(sl.standings[0].status, gates.EXCLUDED)
        self.assertEqual(sl.standings[0].failed, ["calls"])
        self.assertTrue(any("reported eligible, gate excluded" in w and "500" in w and "1,000" in w
                            for w in sl.warnings))

    def test_ambiguous_unused_and_missing_references(self):
        rows, listed = runs.recover_references(
            "Uncertain [1, 4].\n[1] https://a.example\n[1] https://b.example\n[2] https://c.example")
        self.assertEqual(rows, [])
        self.assertEqual(len(listed), 3)

    def test_inline_ignores_code_and_bibliography(self):
        rows, listed = runs.recover_references(
            "Check [owner](https://a.example).\n~~~\nFake [1]\n~~~\n[1] https://b.example")
        self.assertEqual([o["line"] for o in rows], ["inline 1"])
        self.assertEqual(listed, ["https://b.example"])

    def test_provider_spans_take_precedence(self):
        data = json.loads((FIX / "quick.json").read_text())
        ann = data["output"][0]["content"][0]["annotations"][0]
        ann.update(uncited=False, start_index=1, end_index=10)
        _, rows, _, _ = runs.adapt_openrouter_json(data)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["line"].startswith("provider "))

"""Offline checks for explicit source attribution, independent of factual verification."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from test_runs import run_cmd
from agentic_research import runs

FIX = Path(__file__).parent / "fixtures" / "openrouter"


class ReferencePrecision(unittest.TestCase):
    def replay(self, name):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source = FIX / (name + ".json")
        run = Path(run_cmd("import", source, "--vault", tmp.name, "--adapter", "openrouter-json").strip())
        self.assertEqual(source.read_bytes(), (run / "raw/report.json.raw").read_bytes())
        claims = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
        cites = runs.parse_table((run / "citations.md").read_text(), "citations", runs.CIT_COLS)
        urls = {c["ID"]: c["URL"] for c in cites}
        if claims:
            self.assertTrue(all(c["status"] == "unverified" for c in runs.build_ledger(run)["claims"]))
        return [(c["Line"], urls[c["Cites"]], c["Claim"]) for c in claims], cites

    def test_source_mapping_for_every_benchmark_answer(self):
        expected = json.loads((FIX / "expected-links.json").read_text())
        self.assertEqual(len(expected), 10)
        for name, pairs in expected.items():
            with self.subTest(name=name):
                rows, _ = self.replay(name)
                actual = [location.split()[1].rstrip(",") + " " + url for location, url, _ in rows]
                self.assertCountEqual(actual, pairs)
                self.assertEqual(len(set(rows)), len(rows), "Repeated source on one line needs distinct claims")

    def test_eurostat_never_invents_urls_or_swaps_year_suffixes(self):
        self.assertEqual(self.replay("eurostat-quick"), ([], []))
        rows, cites = self.replay("eurostat-standard")
        self.assertEqual(len(cites), 3)
        self.assertEqual([r[0] for r in rows], ["named 5", "named 6", "named 7", "named 16", "named 19", "named 19"])
        self.assertEqual(rows[0][1:], ("https://aibarometer.eu/explorer", "2023: 8.1%"))
        self.assertIn("ddn-20251211-2", rows[1][1])
        self.assertEqual(rows[1][1], rows[2][1])
        self.assertIn("statistics-explained", rows[3][1])
        self.assertEqual([r[1] for r in rows[-2:]], [rows[1][1], rows[0][1]])

    def test_github_target_is_not_evidence(self):
        self.assertFalse(self.replay("github-quick")[0])
        rows, cites = self.replay("github-standard")
        self.assertFalse(rows)
        self.assertEqual([c["Occurrences"] for c in cites], ["list only"])

    def test_doi_and_linked_doi_preserve_attribution(self):
        common = ["10.1073/pnas.1209746109", "10.1073/pnas.2115397118", "10.1073/pnas.1911695117"]
        quick = common + ["10.1073/pnas.2610441123", "10.1038/s41562-024-02009-0"]
        for profile, dois in (("quick", quick), ("standard", common)):
            rows, urls = self.replay("papers-" + profile)
            expected = ["https://doi.org/" + doi for doi in dois]
            self.assertEqual([cite["URL"] for cite in urls], expected)
            self.assertEqual([url for _, url, _ in rows], expected)
            self.assertIn("Shu et al.", rows[0][2])
            self.assertIn("retracted", rows[1][2])
            self.assertIn("Kristal et al.", rows[2][2])
            if profile == "quick":
                self.assertIn("Kristal et al.", rows[3][2])
                self.assertIn("Zickfeld et al.", rows[4][2])
            else:
                self.assertEqual({r[0].split()[0] for r in rows}, {"doi"})

    def test_history_labels_preserve_source_and_scope(self):
        for profile, lines, unused in (("quick", [5, 5, 8, 8, 9, 10, 10, 13, 13], 2),
                                       ("standard", [1, 1, 4, 4, 5, 6, 9, 9, 10], 1)):
            rows, cites = self.replay("history-" + profile)
            self.assertEqual([int(line.split()[1]) for line, _, _ in rows], lines)
            self.assertEqual(sum(r["Occurrences"] == "list only" for r in cites), unused)
            aliases = [url for line, url, _ in rows if line.startswith("alias ")]
            self.assertEqual(aliases, ["https://exa.ai/docs/admin/billing"] * 4)
            self.assertTrue(all(not re.match(r"^\d+\.", claim) for _, _, claim in rows))

    def test_ambiguous_names_and_wrong_dates_stay_unassigned(self):
        rows, listed = runs.recover_references(
            "Uncertain [Group, 2024a]. Wrong year [Group, 2023].\n## References\n"
            "1. [Group (2024a)](https://a.example)\n2. [Group (2024a)](https://b.example)")
        self.assertFalse(rows)
        self.assertEqual(len(listed), 2)

    def test_document_alias_requires_unique_url_and_matching_title(self):
        for defs in ["[ABC Pricing and fees](https://other.example/pricing)",
                     "[ABC Pricing and fees](https://abc.example/costs)",
                     "[ABC Pricing and fees](https://abc.example/pricing)\n"
                     "[ABC Pricing and fees](https://abc.example/docs/pricing)"]:
            self.assertFalse(runs.recover_references("Price [ABC Pricing, 2026].\nSources:\n" + defs)[0])

    def test_failed_prompt_target_keeps_separate_evidence(self):
        data = dict(status="completed", output=[dict(type="message", content=[dict(type="output_text",
                    text="Not found (https://a.example). A later [record](https://b.example) exists.")])])
        _, rows, listed, _ = runs.adapt_openrouter_json(data, "Check https://a.example")
        self.assertEqual([r["url"] for r in rows], ["https://b.example"])
        self.assertEqual(listed, ["https://a.example"])

    def test_independent_status_report_survives_target_filter(self):
        text = "The requested URL (https://a.example) is unavailable per [monitor](https://b.example)."
        data = dict(status="completed", output=[dict(type="message", content=[dict(type="output_text", text=text)])])
        _, rows, listed, _ = runs.adapt_openrouter_json(data)
        self.assertEqual([r["url"] for r in rows], ["https://b.example"])
        self.assertEqual(listed, ["https://a.example"])

    def test_doi_boundaries_code_and_duplicate(self):
        rows, _ = runs.recover_references(
            "Study (10.1234/abc(x)). Another `10.1234/ignored` paper. "
            "Result DOI: 10.1234/xyz, [link](https://doi.org/10.1234/xyz).")
        self.assertEqual([r["url"] for r in rows], ["https://doi.org/10.1234/abc%28x%29", "https://doi.org/10.1234/xyz"])

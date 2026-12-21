"""Replay the catalogue citations, retaining the original unjudged claims."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import adequacy, catalogue, runs
from test_quote_replay import FIX, fixtures
from test_runs import run_cmd


class SourceAdequacy(unittest.TestCase):
    def setUp(self):
        self.data = dict(fixtures())
        self.pages = {}
        tails = json.loads((FIX.parent / "catalogue-suffixes.json").read_text(encoding="utf-8"))
        for name, tail in tails.items():
            text = self.data[name]["structured"]["passage"] + tail["suffix"]
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), tail["text_sha256"])
            self.pages[name] = text

    def test_saved_catalogue_claims(self):
        for name, page in self.pages.items():
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / "answer.json"
                source.write_text(self.data[name]["structured"]["text"], encoding="utf-8")
                run = Path(run_cmd("import", source, "--vault", tmp, "--adapter", "structured-json").strip())

                def fetch(url, out):
                    Path(out).write_text(page, encoding="utf-8")
                    return True

                with contextlib.redirect_stderr(io.StringIO()):
                    runs.fetch_run(str(run), 10, fetcher=fetch, pace=0)
                run_cmd("locate", run)
                report = run / "source-adequacy.json"
                flags = json.loads(report.read_text())
                self.assertEqual(set(flags), {f"O-{i:03d}" for i in range(1, 5)})
                self.assertEqual([x["reason"] for x in flags.values()],
                                 ["passage-needed", "missing-excerpt"] * 2)
                rows = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
                self.assertEqual([x["Quote check"] for x in rows], ["no-quote", "quote-missing"] * 2)
                self.assertTrue(all(x["Verdict"] == "unjudged" for x in rows))
                self.assertTrue(all(x["adequacy"] for x in catalogue.run_project(run)[1]))
                run_cmd("judge", run, "O-002", "contradicts", "--by", "human:test", "--note", "Check edition")
                judged = (run / "claims.md").read_text()
                run_cmd("locate", run)
                self.assertEqual((run / "claims.md").read_text(), judged)
                self.assertEqual(json.loads(report.read_text()), flags)
                (run / "raw/sources/C-001.md.raw").write_text("changed")
                self.assertFalse(any(x["adequacy"] for x in catalogue.run_project(run)[1]))
                run_cmd("locate", run)
                self.assertEqual(json.loads(report.read_text()), {})

    def test_metadata_and_supported_excerpts(self):
        for page in self.pages.values():
            for claim, quote, status in [
                ("The title has an ISBN.", "", "no-quote"),
                ("Chapter II is listed in the table of contents.", "", "no-quote"),
                ("Chapter II is available for download.", "", "no-quote"),
                ("It was released in June.", "", "no-quote"),
                ("The description says this.", "This is an automatically generated summary.", "quote-located"),
                ("No usable quote.", "unavailable", "not-checked"),
            ]:
                row = {"ID": "O-001", "Claim": claim, "Quote": quote, "Quote check": status}
                self.assertEqual(list(adequacy.assess(page, [row])), [])

    def test_full_text_and_incomplete_pages(self):
        for name, case in self.data.items():
            for arm in ("prose", "structured"):
                self.assertFalse(adequacy.catalogue_signals(case[arm]["passage"]))
        for page in self.pages.values():
            for body in ("CHAPTER II. A different story", "## 2. Chapter text", "START OF THE PROJECT GUTENBERG"):
                self.assertFalse(adequacy.catalogue_signals(page + "\n" + body))
        self.assertFalse(adequacy.catalogue_signals("Download EPUB. ISBN 1234."))
        self.assertFalse(adequacy.catalogue_signals("About this ebook https://test.example/ISBN/EPUB Read online"))

"""Offline mechanical verification, including the saved evidence contract."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import quotes, runs
from test_runs import run_cmd


class QuoteChecks(unittest.TestCase):
    def test_only_whitespace_is_flexible(self):
        page = "📚 Start. A  small\r\nline\twith words. End."
        result = quotes.verify(page, "A small line with words.")
        self.assertEqual(result["status"], "quote-located")
        span, = result["spans"]
        self.assertEqual(span["text"], "A  small\r\nline\twith words.")
        self.assertEqual(span["text"], page[span["start"]:span["end"]])
        self.assertEqual(quotes.verify(page, "small")["status"], "quote-weak")
        self.assertEqual(quotes.verify(page, "  ")["status"], "not-checked")

    def test_variants_never_return_candidate_evidence(self):
        for page, q, reason in [
            ("An exact quote", "an exact quote", "case-variant"),
            ("“A line”", "‘A line’", "punctuation-variant"),
            ("A—B", "a-b", "case-and-punctuation-variant"),
            ("He must go", "He may go", "absent"),
            ("The catfish", "cat", "absent"),
            ("foo_bar", "bar", "absent"),
            ("A *new* line", "A new line", "absent"),
            ("No", "Ｎｏ", "absent"),
        ]:
            with self.subTest(q=q):
                self.assertEqual(quotes.verify(page, q),
                                 dict(status="quote-missing", reason=reason, spans=[]))

    def test_ordered_ranges_and_literal_ellipsis(self):
        page = "First word, other words, last word."
        check = quotes.verify(page, "First word", "last word")
        self.assertEqual([x["text"] for x in check["spans"]], ["First word", "last word"])
        self.assertEqual(quotes.verify(page, "last word", "First word")["spans"], [])
        self.assertEqual(quotes.verify(page, "First word", "word, other")["spans"], [])
        self.assertEqual(quotes.verify(page, "First word … last word")["spans"], [])

    def test_ambiguous_excerpts(self):
        for claim in ("«one» «two»", "«nested «fragment»»", "«unfinished", "»reversed«"):
            self.assertFalse(quotes.single_excerpt(claim))

    def test_cli_saved_spans_and_stale_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "claims.json"
            src.write_text(json.dumps(dict(
                sources=[dict(id="S1", url="https://a.example"), dict(id="S2", url="https://b.example")],
                claims=[dict(text="It says «First word … last word».", source_ids=["S1"]),
                        dict(text="It says «First word and last word».", source_ids=["S1"]),
                        dict(text="It says «First word and last word».", source_ids=["S1", "S2"])])))
            run = Path(run_cmd("import", src, "--adapter", "structured-json", "--vault", tmp).strip())
            checks = run / "quote-checks.json"
            claims = run / "claims.md"
            run_cmd("locate", run)
            self.assertEqual(json.loads(checks.read_text())["O-001"]["status"], "not-checked")

            def fetch(url, out):
                Path(out).write_bytes(b"First word\r\nand last word")
                return True

            with contextlib.redirect_stderr(io.StringIO()):
                runs.fetch_run(str(run), 10, fetcher=fetch, pace=0)
            run_cmd("locate", run)
            results = json.loads(checks.read_text())
            self.assertEqual(set(results), {"O-001", "O-002"})
            self.assertEqual(results["O-001"]["status"], "quote-missing")
            self.assertEqual(results["O-002"]["spans"][0]["text"], "First word\r\nand last word")
            (run / "raw/quote-selectors.json").write_text("{")
            run_cmd("locate", run)
            self.assertEqual(json.loads(checks.read_text())["O-001"]["reason"], "invalid-selector")
            snapshot = run / "raw/sources/C-001.md.raw"
            citations = run / "citations.md"
            saved = citations.read_bytes()
            cits = runs.parse_table(citations.read_text(), "citations", runs.CIT_COLS)
            cits[0]["SHA-256"] = ""
            runs.write_table(str(citations), "citations", runs.CIT_COLS, cits)
            run_cmd("locate", run)
            self.assertEqual(json.loads(checks.read_text())["O-002"]["reason"], "missing-hash")
            citations.write_bytes(saved)
            snapshot.write_text("changed")
            run_cmd("locate", run)
            stale = json.loads(checks.read_text())["O-002"]
            self.assertEqual(stale["reason"], "snapshot-changed")
            self.assertEqual(stale["spans"], [])
            rows = runs.parse_table(claims.read_text(), "claims", runs.CLM_COLS)
            rows[1].update({"Quote": "", "Verdict": "partial", "Judged by": "human:reader"})
            runs.write_table(str(claims), "claims", runs.CLM_COLS, rows)
            run_cmd("locate", run)
            self.assertNotIn("O-002", json.loads(checks.read_text()))
            edited = runs.parse_table(claims.read_text(), "claims", runs.CLM_COLS)[1]
            self.assertEqual((edited["Quote check"], edited["Verdict"], edited["Judged by"]),
                             ("no-quote", "partial", "human:reader"))

    def test_fragment_range_takes_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "report.md"
            src.write_text("«Another quoted string» [source](https://a.example/#:~:text=First%20word,last%20word).")
            run = Path(run_cmd("import", src, "--vault", tmp).strip())

            def fetch(url, out):
                Path(out).write_text("First word followed by last word")
                return True

            with contextlib.redirect_stderr(io.StringIO()):
                runs.fetch_run(str(run), 10, fetcher=fetch, pace=0)
            run_cmd("locate", run)
            check = json.loads((run / "quote-checks.json").read_text())["O-001"]
            self.assertEqual(check["reason"], "range")
            self.assertEqual([x["text"] for x in check["spans"]], ["First word", "last word"])

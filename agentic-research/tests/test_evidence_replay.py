"""Frozen answers only. Support labels come from the independent page review."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import proposals, runs

FIX = Path(__file__).parent / "fixtures" / "evidence-replay"


class EvidenceReplay(unittest.TestCase):
    def test_authored_pairs(self):
        files = sorted(FIX.glob("*.json"))
        self.assertEqual(len(files), 12)
        retained = 0
        for path in files:
            data = json.loads(path.read_text(encoding="utf-8"))
            if path.stem.endswith("-structured"):
                rows = proposals.adapt(json.loads(data["answer"], object_pairs_hook=proposals.unique_fields))[1]
            else:
                # The original annotations all had zero-length spans, i.e. no provider pairs.
                part = dict(type="output_text", text=data["answer"])
                rows = runs.adapt_openrouter_json(dict(model=data["model"], status="completed",
                    output=[dict(type="message", content=[part])]))[1]
            self.assertEqual(len(rows), 4, path.name)
            self.assertEqual(len(data["claims"]), 4)
            for row, gold in zip(rows, data["claims"]):
                with self.subTest(case=path.stem, item=gold["id"]):
                    self.assertEqual(row["url"], gold["url"])
                    # A URL used as its own Markdown label can remain visible.
                    self.assertEqual(row["claim"].removesuffix(" " + row["url"]), gold["claim"])
                    retained += gold["supported"]
        self.assertEqual(retained, 20)

    def test_bracket_boundaries(self):
        for url in ("https://example.org/a_(b)", "https://[2001:db8::1]",
                    "https://example.org/?q[]=x&b[key]=2#part", "https://example.org/a%5D"):
            with self.subTest(url=url):
                text = f"Claim [{url}]."
                self.assertEqual(runs.line_citations(text), [(6, len(text) - 1, url, "", None)])
                self.assertEqual(runs.claim_text(text), "Claim.")
                self.assertEqual(runs.line_citations(url)[0][2], url)

    def test_attribution_and_fragment(self):
        text = "One. [https://example.org/a#:~:text=some%20text] [https://example.org/b] Two."
        rows = runs.segment_occurrences(text, 1)
        self.assertEqual([r["claim"] for r in rows], ["One.", "One."])
        self.assertEqual(rows[0]["quote"]["exact"], "some text")
        self.assertEqual(runs.segment_occurrences("[https://example.org] Next.", 1)[0]["claim"], "")

    def test_markdown_preserved(self):
        text = "See [https://a.org](https://b.org)."
        self.assertEqual(runs.line_citations(text)[0][2:4], ("https://b.org", "https://a.org"))
        self.assertEqual(runs.claim_text(text), "See https://a.org.")
        self.assertEqual(runs.line_citations("See [https://a.org/end:].")[0][2], "https://a.org/end:")
        for text in ("![https://a.org]", r"\[https://a.org]", "[https://a.org][ref]",
                     "![https://a.org x]", "[https://a.org x]:", "[https://a.org]x", "[https://a.org]:"):
            self.assertEqual(runs.line_citations(text), [])
            self.assertEqual(runs.claim_text(text), text)

    def test_punctuation_and_multiple_sentences(self):
        for text in ("One ([https://a.org]). Two.", "One [https://a.org]. Two."):
            row, = runs.segment_occurrences(text, 1)
            self.assertEqual((row["claim"], row["url"]), ("One.", "https://a.org"))

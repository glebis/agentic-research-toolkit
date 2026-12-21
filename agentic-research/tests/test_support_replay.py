"""Offline replay of 18 answers. Support is inherited from the frozen review
only for an exact claim and URL match. No source judgments enter the importer.
"""
import contextlib
import hashlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import proposals, runs

FIX = Path(__file__).parent / "fixtures" / "support-replay"


def fixtures():
    for path in sorted(FIX.glob("*.json")):
        yield path.stem, json.loads(path.read_text(encoding="utf-8"))


def response(data):
    content = dict(type="output_text", text=data["text"], annotations=data["annotations"])
    return dict(status="completed", model=data["model"], output=[dict(type="message", content=[content])])


def replay():
    for topic, data in fixtures():
        with contextlib.redirect_stderr(io.StringIO()):
            prose = runs.adapt_openrouter_json(response(data["prose"]))[1]
        answer = json.loads(data["structured"]["text"], object_pairs_hook=proposals.unique_fields)
        for arm, rows in (("prose", prose), ("structured", proposals.adapt(answer)[1])):
            yield topic, arm, data[arm]["expected"], rows


class SupportReplay(unittest.TestCase):
    def test_exact_claim_url_pairs(self):
        for topic, arm, expected, rows in replay():
            with self.subTest(topic=topic, arm=arm):
                self.assertEqual(len(expected), 4)
                self.assertEqual([(r["claim"], r["url"]) for r in rows],
                                 [(r["claim"], r["url"]) for r in expected])
                if topic == "gdp" and arm == "prose":
                    self.assertEqual([r["label"] for r in rows], ["Table 1", "", "Table 1", "Table 1"])

    def test_answer_integrity_and_control_baseline(self):
        labels = copies = total = 0
        self.assertEqual(len(list(fixtures())), 6)
        for topic, data in fixtures():
            for payload in data.values():
                self.assertEqual(hashlib.sha256(payload["text"].encode()).hexdigest(), payload["text_sha256"])
            control = data["control"]
            answers = json.loads(control["text"])
            self.assertEqual(len(answers), 4)
            for actual, gold in zip(answers, control["expected"]):
                self.assertEqual(actual["id"], gold["id"])
                total += 1
                labels += actual["label"] == gold["label"]
                copies += actual["span"] == ("" if gold["label"] == "absent" else gold["record"])
        self.assertEqual((total, labels, copies), (24, 24, 21))

    def test_numeric_links_and_reference_keys(self):
        for label in ("1", "42", "1888"):
            self.assertEqual(runs.claim_text(f"Finding [{label}](https://a.example)."), "Finding.")
        self.assertEqual(runs.claim_text("Built in [1912](https://a.example)."), "Built in 1912.")
        rows, _ = runs.recover_references("The year was [1912].\n\n[1912]: https://a.example")
        self.assertEqual(rows[0]["claim"], "The year was.")

    def test_source_notes_keep_scope_and_locator(self):
        rows, listed = runs.recover_references(
            "Earlier. Result. [SOURCE: https://a.example/A_(B) (Table 2)] "
            "[Source: https://b.example] Next fact. [Source: https://c.example]")
        self.assertEqual(listed, [])
        self.assertEqual([(r["claim"], r["url"], r["label"]) for r in rows], [
            ("Result.", "https://a.example/A_%28B%29", "Table 2"),
            ("Result.", "https://b.example", ""),
            ("Next fact.", "https://c.example", "")])

    def test_unattached_notes_do_not_cross_boundaries(self):
        for text in ("Fact.\n[Source: https://a.example]", "[Source: https://a.example] Other.",
                     "| Item | Data |\n| --- | --- |\n| Fact | [Source: https://a.example] |"):
            with self.subTest(text=text):
                self.assertEqual(runs.recover_references(text), ([], ["https://a.example"]))
        self.assertEqual(runs.recover_references("```\nFact. [Source: https://a.example]\n```"), ([], []))

    def test_retained_source_support(self):
        for arm, expected in (("prose", (21, 19)), ("structured", (13, 13))):
            retained = [g for _, kind, gold, rows in replay() if kind == arm
                        for g, row in zip(gold, rows)
                        if (g["claim"], g["url"]) == (row["claim"], row["url"])]
            self.assertEqual((sum(g["slot"] for g in retained),
                              sum(g["support"] == "supported" for g in retained)), expected)

    def test_punctuation_and_non_year_keys(self):
        rows, _ = runs.recover_references("Result. [Source: https://a.example/paper.,]")
        self.assertEqual(rows[0]["url"], "https://a.example/paper")
        rows, _ = runs.recover_references("Result [4567].\n\n[4567]: https://a.example")
        self.assertEqual(rows[0]["label"], "4567")

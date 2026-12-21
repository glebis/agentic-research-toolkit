"""Frozen section/quote benchmark. Test text presence, never section or meaning."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import runs
from test_runs import run_cmd

FIX = Path(__file__).parent / "fixtures" / "quote-replay"


def fixtures():
    for path in sorted(FIX.glob("*.json")):
        yield path.stem, json.loads(path.read_text(encoding="utf-8"))


def replay(name, arm, data, passage):
    """Run the unchanged adapters, feeding only the cited snapshot to fetch."""
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "answer.json"
        text = data["text"]
        adapter = "structured-json"
        if arm == "prose":
            adapter = "openrouter-json"
            content = dict(type="output_text", text=text, annotations=data["annotations"])
            text = json.dumps(dict(model=data["model"], status="completed",
                                   output=[dict(type="message", content=[content])]))
        source.write_text(text, encoding="utf-8")
        try:
            run = Path(run_cmd("import", source, "--vault", tmp, "--adapter", adapter).strip())
        except json.JSONDecodeError:
            if (name, arm) == ("websocket", "structured"):
                return None
            raise

        def fetch(url, out):
            if url.split("#")[0] != data["url"]:
                return False
            Path(out).write_text(passage, encoding="utf-8")
            return True

        with contextlib.redirect_stderr(io.StringIO()):
            runs.fetch_run(str(run), 100, fetcher=fetch, pace=0)
        run_cmd("locate", run)
        table = (run / "claims.md").read_text(encoding="utf-8")
        return runs.parse_table(table, "claims", runs.CLM_COLS)


class QuoteReplay(unittest.TestCase):
    def test_source_wording(self):
        # The catalogue has no chapter text. It cannot settle an edition dispute.
        total = changed = 0
        for name, case in fixtures():
            for arm in ("prose", "structured"):
                data = case[arm]
                for mark, q, label in data["marks"]:
                    if label in ("catalogue", "uncited"):
                        continue
                    with self.subTest(mark=mark):
                        total += 1
                        changed += label != "verbatim"
                        check = runs.quotes.verify(data["passage"], q)
                        expected = "quote-located" if label == "verbatim" else "quote-missing"
                        self.assertEqual(check["status"], expected)
                        self.assertEqual([s["text"] for s in check["spans"]],
                                         [q] if label == "verbatim" else [])
        self.assertEqual((total, changed), (22, 4))

    def test_control_evidence_comes_from_the_named_record(self):
        correct = copies = 0
        for name, case in fixtures():
            data = case["control"]
            records = data["packet"]["records"]
            answers = json.loads(data["text"])
            self.assertEqual(len(answers), 4)
            for pair, answer, gold in zip(data["packet"]["pairs"], answers, data["expected"]):
                with self.subTest(name=name, pair=pair["id"]):
                    record = records[pair["record"]]
                    self.assertEqual(answer["id"], pair["id"])
                    self.assertEqual(answer["label"], gold)
                    # Even a correct model decision can carry a fabricated span.
                    self.assertEqual(answer["span"], pair["claim"])
                    check = runs.quotes.verify(record, answer["span"])
                    self.assertEqual(check["status"], "quote-located" if gold == "supported" else "quote-missing")
                    self.assertEqual([s["text"] for s in check["spans"]], [record] if gold == "supported" else [])
                    if gold == "wrong_section":
                        self.assertIn(pair["claim"], records.values())
                    correct += 1
                    copies += answer["span"] == record
        self.assertEqual((correct, copies), (24, 12))

    def test_import_fetch_locate(self):
        checked = []
        for name, case in fixtures():
            for arm in ("prose", "structured"):
                data = case[arm]
                with self.subTest(name=name, arm=arm):
                    rows = replay(name, arm, data, data["passage"])
                    if rows is None:
                        self.assertEqual((name, arm), ("websocket", "structured"))
                        continue
                    self.assertTrue(all(r["Verdict"] == "unjudged" for r in rows))
                    for r in rows:
                        if not r["Quote"]:
                            continue
                        labels = {label for _, q, label in data["marks"] if q == r["Quote"]}
                        self.assertEqual(len(labels), 1)
                        label = labels.pop()
                        expected = "quote-located" if label == "verbatim" else "quote-missing"
                        self.assertEqual(r["Quote check"], expected)
                        checked.append(label)
        self.assertEqual(checked.count("verbatim"), 11)
        self.assertEqual(checked.count("catalogue"), 4)
        self.assertTrue({"changed", "typography", "truncated+typography"} <= set(checked))

    def test_answer_integrity(self):
        self.assertEqual(len(list(fixtures())), 6)
        for _, case in fixtures():
            for data in case.values():
                self.assertEqual(hashlib.sha256(data["text"].encode()).hexdigest(), data["text_sha256"])

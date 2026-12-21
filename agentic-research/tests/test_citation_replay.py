"""Replay the three-way benchmark. No live requests or source-support judgments."""
import contextlib
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import proposals, runs

FIX = Path(__file__).parent / "fixtures" / "citation-replay"
# Frozen first-pass marks. Numbers are URL positions in the original prose, never
# positions in provider annotations or the production parser's source inventory.
MARKS = {
    "panama": [(1, "two distinct agreements", [5]), (4, "Treaties signed", [5]),
               (5, "entered into force", [4]), (6, "full control", [1, 3]),
               (9, "Governed the transition", [3, 4]), (10, "remains permanently neutral", [6]),
               (13, "no termination date", [6]), (14, "neutral international", [6]),
               (15, "act independently", [6])],
    "emoji": [(5, "Unicode Code Point / Shaking Face: U+1FAE8", [1]),
              (5, "First Emoji Version / Shaking Face: 15.0", [1]),
              (6, "Unicode Code Point / Face with bags under eyes: U+1FAE9", [2]),
              (6, "First Emoji Version / Face with bags under eyes: 16.0", [2])],
    "wright": [],
    "http": [(1, "Section 15.4.5", [1, 2]), (3, "Section 4.3.4", [3])],
    "census": [(7, "Resident Population / California: 39,538,223", [2]),
               (7, "Apportionment Population / California: 39,576,757", [1]),
               (8, "Resident Population / Texas: 29,145,505", [2]),
               (8, "Apportionment Population / Texas: 29,183,290", [1])],
    "frankenstein": [(1, "named Victor", [1]), (1, "name to Henry", [2]),
                     (1, "authored by Mary Shelley", [1]), (1, "actor Colin Clive", [2]),
                     (3, "significant departure", [1, 2]), (3, "philosophical implications", [1, 2]),
                     (3, "official studio credits", [1, 2])],
}


def fixture(name):
    data = json.loads((FIX / (name + ".json")).read_text(encoding="utf-8"))
    for mode in ("prose", "structured", "hybrid"):
        if hashlib.sha256(data[mode].encode()).hexdigest() != data[mode + "_sha256"]:
            raise ValueError(f"{name} {mode} changed")
    return data


def response(data):
    part = dict(type="output_text", text=data["prose"], annotations=data["annotations"])
    return dict(model=data["model"], status="completed", output=[dict(type="message", content=[part])])


def replay():
    for name, marks in MARKS.items():
        data = fixture(name)
        urls = re.findall(r"https?://[^\s)]+", data["prose"])
        expected = [(n, phrase, urls[i-1]) for n, phrase, ids in marks for i in ids]
        remaining = expected.copy()
        with contextlib.redirect_stderr(io.StringIO()):
            _, rows, _, _ = runs.adapt_openrouter_json(response(data))
        for row in rows:
            line = int(re.search(r"\d+", row["line"])[0])
            anchors = {phrase for n, phrase, _ in marks if n == line and phrase in row["claim"]}
            if len(anchors) == 1:
                key = (line, anchors.pop(), row["url"])
                if key in remaining:
                    remaining.remove(key)
        yield name, len(expected), len(rows), len(expected) - len(remaining)


class CitationReplay(unittest.TestCase):
    def test_exact_associations(self):
        for name, expected, actual, correct in replay():
            with self.subTest(name=name):
                self.assertEqual((actual, correct), (expected, expected))

    def test_list_only(self):
        data = fixture("wright")
        rows, listed = runs.recover_references(data["prose"])
        self.assertEqual(rows, [])
        self.assertEqual(listed, re.findall(r"https?://\S+", data["prose"]))

    def test_saved_structured_and_hybrid_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.md"
            for name in MARKS:
                with self.subTest(name=name):
                    data = fixture(name)
                    answer = json.loads(data["structured"], object_pairs_hook=proposals.unique_fields)
                    _, rows, _, _ = proposals.adapt(answer)
                    sources = {x["id"]: x["url"] for x in answer["sources"]}
                    self.assertEqual([(r["claim"], r["url"]) for r in rows],
                                     [(c["text"], sources[k]) for c in answer["claims"] for k in c["source_ids"]])
                    report.write_bytes(data["prose"].encode())
                    packet = proposals.packet(report)
                    self.assertEqual(packet["inventory_sha256"], data["inventory_sha256"])
                    reply = json.loads(data["hybrid"], object_pairs_hook=proposals.unique_fields)
                    self.assertEqual(reply["sha256"], packet["sha256"])
                    self.assertEqual(reply["inventory_sha256"], packet["inventory_sha256"])
                    if name in ("emoji", "wright"):
                        result = proposals.review(packet, reply)
                        self.assertTrue(result["review_only"])
                        expected = [(5, "S1"), (6, "S2")] if name == "emoji" else [(4, "S2"), (10, "S3")]
                        self.assertEqual([(x["line"], x["source_id"]) for x in result["suggestions"]], expected)
                    else:
                        self.assertTrue(any(packet["body"].get(str(x["line"])) != x["claim"]
                                            for x in reply["proposals"]))
                        with self.assertRaisesRegex(ValueError, "duplicate, unknown or ambiguous proposal"):
                            proposals.review(packet, reply)

    def test_table_scope_and_ambiguity(self):
        text = ("| Site | Current | Prior |\n| --- | --- | --- |\n"
                "| Hill | 42 [1] | 42 [1] |\n| Lake | 12 [2] | 7 [3] |\n"
                "## Sources and Notes\n- __[1]__ [Both](https://site.example/both)\n"
                "- **[2]** A https://site.example/a\n- **[2]** B https://site.example/b\n"
                "## Further reading\n- **[3]** C https://site.example/c")
        rows, listed = runs.recover_references(text)
        self.assertEqual([(r["line"], r["claim"], r["url"]) for r in rows], [
            ("numbered 3", "Current / Hill: 42", "https://site.example/both"),
            ("numbered 3", "Prior / Hill: 42", "https://site.example/both")])
        self.assertEqual(set(listed), {"https://site.example/a", "https://site.example/b"})

    def test_labelled_source_does_not_inherit_parent(self):
        text = ("- Unrelated statement\n  - Source [X-7]: [Archive](https://archive.example/doc)\n"
                "Source [Y]: We measured twice [here](https://lab.example/result).")
        rows, listed = runs.recover_references(text)
        self.assertEqual(listed, ["https://archive.example/doc"])
        self.assertEqual([r["url"] for r in rows], ["https://lab.example/result"])

    def test_ordinary_headings_and_metadata(self):
        for heading in ("Source Analysis", "How to reference figures"):
            text = (f"## {heading}\n[1] Sales rose at [the site](https://site.example/report).\n"
                    "## Source List\n**[2]** https://site.example/data\n"
                    "A later [update](https://site.example/latest) corrected the dates.")
            rows, listed = runs.recover_references(text)
            self.assertEqual([r["url"] for r in rows],
                             ["https://site.example/report", "https://site.example/latest"])
            self.assertEqual(listed, ["https://site.example/data"])

    def test_cli_preserves_unjudged_rows(self):
        from test_runs import run_cmd
        with tempfile.TemporaryDirectory() as vault:
            source = Path(vault) / "response.json"
            for name in MARKS:
                data = fixture(name)
                source.write_text(json.dumps(response(data)), encoding="utf-8")
                run = Path(run_cmd("import", source, "--vault", vault, "--adapter", "openrouter-json").strip())
                self.assertEqual(source.read_bytes(), (run / "raw/report.json.raw").read_bytes())
                claims = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
                direct, _ = runs.recover_references(data["prose"])
                self.assertEqual(len(claims), len(direct))
                self.assertTrue(all(c["Verdict"] == "unjudged" for c in claims))
                if claims:
                    self.assertTrue(all(c["status"] == "unverified" for c in runs.build_ledger(run)["claims"]))

    def test_marker_formatting_and_heading_boundaries(self):
        for heading in ("## References", "## Versioned Source List", "**Sources & Notes**"):
            for marker in ("**[1]**", "__[1]:__", "**[1]**:", "__1.__"):
                with self.subTest(heading=heading, marker=marker):
                    rows, _ = runs.recover_references(
                        f"Result [1].\n{heading}\n- {marker} https://test.example/paper")
                    self.assertEqual([r["url"] for r in rows], ["https://test.example/paper"])
        for marker in ("**[1]__", "**[1]:**:", "**[1]", "__[1]__::"):
            rows, _ = runs.recover_references(
                f"Result [1].\n## References\n- {marker} https://test.example/paper")
            self.assertFalse(rows)

    def test_listing_ends_at_prose_and_preserves_url_parentheses(self):
        rows, listed = runs.recover_references(
            "## Sources and Notes\n\n- **[1]** https://example.com\n\nOrdinary paragraph.\n"
            "[2] The [lab](https://lab.example) reports growth.\n"
            "Source [X]: [Book](https://site.example/a(b))")
        self.assertEqual([r["url"] for r in rows], ["https://lab.example"])
        self.assertEqual(listed, ["https://example.com", "https://site.example/a%28b%29"])

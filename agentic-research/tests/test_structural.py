"""Frozen live replay and paired negative controls. Count occurrences, not unique URLs."""
import contextlib
import hashlib
import io
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import runs

FIX = Path(__file__).parent / "fixtures" / "attribution"


def load(name):
    return json.loads((FIX / (name + ".json")).read_text(encoding="utf-8"))


def replay():
    for name, gold in load("frozen-annotations").items():
        with contextlib.redirect_stderr(io.StringIO()):
            _, rows, _, extra = runs.adapt_openrouter_json(load(name))
        text = extra["report"]
        if hashlib.sha256(text.encode()).hexdigest() != gold["answer_sha256"]:
            raise ValueError(f"{name} answer changed")
        expected = gold["associations"]
        used = set()
        for row in rows:
            line = int(re.search(r"\d+", row["line"])[0])
            anchors = {g["anchor"] for g in expected if g["line"] == line
                       and g["anchor"].casefold() in row["claim"].casefold()}
            candidates = [i for i, g in enumerate(expected) if i not in used
                          and g["line"] == line and g["url"] == row["url"] and anchors == {g["anchor"]}]
            if not candidates:
                continue
            if name.startswith("4"):
                quote = (row["quote"] or {}).get("exact")
                original = text.splitlines()[line - 1].replace("`", "")
                if not quote or '"' + quote + '"' not in original:
                    continue
            used.add(candidates[0])
        yield name, len(expected), len(rows), len(used)


def controls(noise=False):
    for case, key in zip(load("controls"), load("reviewer-key")):
        name = case["id"]
        assert name == key["id"]
        annotations = [dict(type="url_citation", url="https://noise.example/unrelated",
                            start_index=0, end_index=0, uncited=True)] if noise else []
        part = dict(type="output_text", text=case["text"], annotations=annotations)
        data = dict(status="completed", output=[dict(type="message", content=[part])])
        with contextlib.redirect_stderr(io.StringIO()):
            _, rows, _, _ = runs.adapt_openrouter_json(data, "Check https://map.example/tile" if name == "D" else "")
        expected = key["expected_claim_fragment_and_url"]
        matched = set()
        for row in rows:
            candidates = [i for i, (frag, url) in enumerate(expected) if i not in matched and frag in row["claim"]]
            if len(candidates) == 1 and expected[candidates[0]][1] == row["url"]:
                if name == "G" and not (row["quote"] and row["quote"]["exact"] in row["claim"]):
                    continue
                matched.add(candidates[0])
        yield name, len(expected), len(rows), len(matched)


class StructuralTests(unittest.TestCase):
    def test_frozen_responses(self):
        results = list(replay())
        self.assertEqual(len(results), 12)
        for name, expected, actual, correct in results:
            with self.subTest(name=name):
                self.assertEqual(actual, correct)
                # Nobel captions have no explicit in-body markers. Keep them in the denominator
                # and permit future correct recovery without accepting any extra links.
                if name not in ("6A", "6B"):
                    self.assertEqual(correct, expected)

    def test_both_control_variants(self):
        for noise in (True, False):
            result = list(controls(noise))
            self.assertEqual(len(result), 8)
            for name, expected, actual, correct in result:
                with self.subTest(name=name, noise=noise):
                    self.assertEqual((actual, correct), (expected, expected))

    def test_bold_body_after_bibliography(self):
        for heading in ("**Findings**", "__Results:__", "**Conclusions**:", "**2.1 Discussion**"):
            text = f"Sources:\n[1] Publisher https://sample.example/one\n\n{heading}\nA cited claim [1]."
            rows, _ = runs.recover_references(text)
            self.assertEqual([(r["claim"], r["url"]) for r in rows],
                             [("A cited claim.", "https://sample.example/one")])
        for heading in ("**Journal of Biology**", "**Findings of Smith**", "**[1]**", "  **Results**"):
            text = f"References:\n{heading}\nVolume 4 [1].\n[1] Title https://sample.example/one"
            self.assertFalse(runs.recover_references(text)[0])
        text = "References:\n**Results**\n[1] Publisher https://sample.example/one"
        self.assertEqual(runs.structure.blocks(text)[-1].kind, "references")
        text = "Further reading\n**Results**\nA finding [source](https://sample.example/one)."
        self.assertEqual(len(runs.recover_references(text)[0]), 1)

    def test_fence_is_a_boundary(self):
        text = '> "A quote without a source."\n~~~text\nhttps://sample.example/a\n~~~\n(Source: https://other.example/b)'
        rows, _ = runs.recover_references(text)
        self.assertEqual(rows, [])

    def test_nested_markers_do_not_split(self):
        for clause in ('“a [1], but b [2]”', '(a [1], but b [2])'):
            self.assertEqual(list(runs.structure.clauses(clause)), [clause])

    def test_doi_expansion_is_single_pass(self):
        url = 'https://doi.org/10.1234/abc'
        text = 'It changed (West et al. 2020a).\nReferences\nWest, W. et al. (2020a) ' + url
        rows, _ = runs.recover_references(text)
        self.assertEqual([r['url'] for r in rows], [url])
        expanded, _ = runs.expand_references('[paper](' + url + ')', {}, set())
        self.assertEqual(expanded, '[paper](' + url + ')')

    def test_conflicting_year_and_number(self):
        text = ('First [1]. Second [Atlas, 2021].\nReferences\n'
                '1. [Atlas](https://a.example)\n1. [Atlas (2022)](https://b.example)')
        self.assertEqual(runs.recover_references(text)[0], [])

    def test_table_headers_and_caption_scope(self):
        rows, _ = runs.recover_references(
            "**Cited paper:**\nA. https://a.example\n"
            "| Name | Announced |\n| --- | --- |\n| Event | May [1] |\n[1] https://b.example")
        self.assertEqual([r["claim"] for r in rows], ["Announced / Event: May"])

    def test_import_preserves_fixtures_and_review_boundary(self):
        import tempfile
        from test_runs import run_cmd
        with tempfile.TemporaryDirectory() as vault:
            for folder, key in [(FIX, "frozen-annotations"), (FIX.parent / "openrouter", "expected-links")]:
                for name in json.loads((folder / (key + ".json")).read_text()):
                    source = folder / (name + ".json")
                    run = Path(run_cmd("import", source, "--vault", vault, "--adapter", "openrouter-json").strip())
                    self.assertEqual(source.read_bytes(), (run / "raw/report.json.raw").read_bytes())
                    rows = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
                    self.assertTrue(all(r["Verdict"] == "unjudged" for r in rows))
                    if rows:
                        self.assertTrue(all(c["status"] == "unverified" for c in runs.build_ledger(run)["claims"]))

    def test_caption_continuation_and_single_author(self):
        rows, listed = runs.recover_references(
            "Result (West et al. 2020).\n**Cited paper:**\nA. Title\n"
            "Journal. https://a.example\n\nReferences\nWest, W. (2020) https://b.example")
        self.assertEqual(rows, [])
        self.assertEqual(listed, ["https://a.example", "https://b.example"])

    def test_inline_caption_and_source_validation(self):
        rows, listed = runs.recover_references(
            "**Citation for X:** https://a.example\nResult [1].\n[1] https://b.example")
        self.assertEqual(listed, ["https://a.example"])
        self.assertEqual([r["url"] for r in rows], ["https://b.example"])
        for bad in ("[a](https://a.example", "[a](https://a.example)foo"):
            blocks = runs.structure.blocks('> "A quotation."\n(Source: ' + bad + ')')
            self.assertEqual(blocks[0].text, '> "A quotation."')

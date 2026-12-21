"""Saved public-domain chapter list and the three frozen index controls."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import adequacy, catalogue, runs
from test_runs import run_cmd

FIX = json.loads((Path(__file__).parent / "fixtures/wikisource-index.json").read_text(encoding="utf-8"))
URL = FIX["url"]
INDEX = FIX["index"]


def row(claim, quote="", check="no-quote", oid="O-001"):
    return {"ID": oid, "Claim": claim, "Quote": quote, "Quote check": check}


def flags(text, url=URL, rows=None):
    if rows is None:
        rows = [row(x["claim"], x["quote"], "quote-missing" if x["quote"] else "no-quote", x["id"])
                for x in FIX["cases"]]
    return dict(adequacy.assess(text, rows, url=url))


class Wikisource(unittest.TestCase):
    def test_index_controls(self):
        warnings = flags(INDEX)
        self.assertEqual(set(warnings), {"K20", "K26"})
        self.assertEqual(warnings["K20"]["reason"], "missing-excerpt")
        self.assertEqual(warnings["K26"]["reason"], "passage-needed")
        self.assertEqual(warnings["K26"]["source_type"], "chapter-index")

    def test_other_book_and_decimal_chapters(self):
        other = "Table of contents\nChapter 1. Start\nChapter 2. Middle\nChapter 3. End"
        self.assertEqual(set(flags(other, "https://en.wikisource.org/wiki/Another_Book")), {"K20", "K26"})

    def test_scope_and_mixed_text(self):
        for url in (URL + "/Chapter_3", URL + "%2FChapter_3", URL + "%252FChapter_3",
                    "https://en.wikisource.org/wiki/..", URL + "?action=edit", URL + "#Chapter_3",
                    URL.replace(".org", ".org.example"), URL.replace("en.", "fr."), ""):
            with self.subTest(url=url):
                self.assertFalse(flags(INDEX, url))
        for marker in ("This book is dedicated", "This work was published", "Retrieved from"):
            self.assertFalse(flags(INDEX + marker + " unexpected text."))
        for page in ("An entire book. " * 400 + INDEX, "## Chapter III\nA complete chapter.\n" + INDEX, INDEX + "\nChapter III. Full text",
                     INDEX + "\n" + "Full text. " * 100, INDEX.replace("CHAPTER II.", "CHAPTER V."),
                     INDEX.replace("LIST OF CHAPTERS.", ""), INDEX + INDEX, "Chapter III. A story."):
            with self.subTest(page=page[:32]):
                self.assertFalse(flags(page))

    def test_listing_claims_and_located_quotes(self):
        for claim in ("Chapter 3 is How Dorothy Saved the Scarecrow.", "Chapter III is titled How Dorothy Saved the Scarecrow.",
                      "Chapter III appears in the index.", "Chapter III follows Chapter II.",
                      "Chapter 25. A statement.", "Chapter III–IV. A statement.",
                      "Chapter III. The introduction mentions Dorothy.", "Book II Chapter III. A claim.",
                      "After Chapter III something happens.", "Section 3. Some fact."):
            with self.subTest(claim=claim):
                self.assertFalse(flags(INDEX, rows=[row(claim)]))
        for state in ("quote-located", "quote-elsewhere", "not-checked"):
            self.assertFalse(flags(INDEX, rows=[row("Chapter III. A passage.", "A passage", state)]))

    def test_import_locate_and_catalogue(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "claims.json"
            claims = [dict(text=x["claim"], source_ids=["S1"]) for x in FIX["cases"]]
            src.write_text(json.dumps(dict(sources=[dict(id="S1", url=URL)], claims=claims)))
            run = Path(run_cmd("import", src, "--adapter", "structured-json", "--vault", tmp).strip())

            def fetch(url, out):
                self.assertEqual(url, URL)
                Path(out).write_text(INDEX, encoding="utf-8")
                return True

            runs.fetch_run(str(run), 1, fetcher=fetch, pace=0)
            run_cmd("locate", run)
            report = run / "source-adequacy.json"
            self.assertEqual(set(json.loads(report.read_text())), {"O-002", "O-003"})
            items = catalogue.run_project(run)[1]
            self.assertEqual(sum("Chapter index" in item["adequacy"] for item in items), 2)
            self.assertTrue(all(item["verdict"] == "unjudged" for item in items))
            (run / "raw/sources/C-001.md.raw").write_text(INDEX + "edited", encoding="utf-8")
            self.assertFalse(any(item["adequacy"] for item in catalogue.run_project(run)[1]))
            run_cmd("locate", run)
            self.assertEqual(json.loads(report.read_text()), {})

    def test_title_and_metadata_filters_are_local(self):
        quote = "They called the little girl by her name"
        self.assertTrue(flags(INDEX, rows=[row(f"Chapter III. «{quote}»", quote, "quote-missing")]))
        self.assertFalse(flags(INDEX, rows=[row(f"Chapter III is titled «{quote}»", quote, "quote-missing")]))
        self.assertTrue(flags(INDEX, rows=[row("Chapter III. The Cyclone.")]))
        self.assertFalse(flags(INDEX, rows=[row("Chapter I. The Cyclone.")]))
        for pair in ("“”", '""', "‘’"):
            claim = f"Chapter III. The text reads {pair[0]}Chapter III{pair[1]}."
            self.assertTrue(flags(INDEX, rows=[row(claim, "Chapter III", "quote-missing")]))
        self.assertFalse(flags(INDEX, rows=[row("Chapter I. “The Cyclone”", "The Cyclone", "quote-missing")]))
        self.assertFalse(flags(INDEX, rows=[row("Chapter I – The  Cyclone.")]))

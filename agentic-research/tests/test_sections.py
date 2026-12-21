"""Section replay reuses the saved responses and text, restoring HTML heading boundaries."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import runs
from test_quote_replay import FIX, fixtures, replay

LAYOUTS = json.loads((FIX.parent / "section-layouts.json").read_text(encoding="utf-8"))


def headed(name, data):
    if "/ebooks/" in data["url"]:  # catalogue, never substitute a book
        return data["passage"]
    layout = LAYOUTS[name]
    page = layout["prefix"] + data["passage"] + layout["suffix"]
    for pos, level, title in reversed(layout["headings"]):
        if not page.startswith(title, pos):
            raise ValueError(title)
        page = (page[:pos].rstrip() + "\n\n" + "#" * level + " " + title + "\n\n"
                + page[pos + len(title):].lstrip())
    page = page.strip()
    if hashlib.sha256(page.encode()).hexdigest() != layout["sha256"]:
        raise ValueError("heading fixture changed")
    return page


def control_page(packet):
    return "".join(f"## Section {key}\n{text}\n" for key, text in packet["records"].items()) + "## End\n"


class Sections(unittest.TestCase):
    def test_imported_occurrences(self):
        flagged = []
        for name, case in fixtures():
            for arm in ("prose", "structured"):
                data = case[arm]
                rows = replay(name, arm, data, headed(name, data))
                for row in rows or []:
                    self.assertEqual(row["Verdict"], "unjudged")
                    if row["Quote check"] == "quote-elsewhere":
                        flagged.append((name, arm, row["ID"]))
        self.assertEqual(flagged, [("json", "structured", f"O-{i:03d}") for i in range(1, 5)])

    def test_named_records(self):
        for name, case in fixtures():
            packet = case["control"]["packet"]
            for pair, label in zip(packet["pairs"], case["control"]["expected"]):
                with self.subTest(topic=name, pair=pair["id"]):
                    result = runs.sections.locate(control_page(packet), "Section " + pair["record"], "",
                                                  pair["claim"])
                    expected = {"wrong_section": "elsewhere", "supported": "in-section", "misquoted": "unknown"}
                    self.assertEqual(result["status"], expected[label])

    def test_correct_scopes_and_catalogues(self):
        for name, case in fixtures():
            for arm in ("prose", "structured"):
                data = case[arm]
                page = headed(name, data)
                for row in replay(name, arm, data, page) or []:
                    if row["Quote check"] not in ("quote-located", "quote-elsewhere"):
                        continue
                    result = runs.sections.locate(page, row["Claim"], data["url"], row["Quote"])
                    with self.subTest(topic=name, arm=arm, row=row["ID"]):
                        if (name, arm) == ("json", "structured"):
                            self.assertEqual(result["found"], ["section 1"])
                        else:
                            self.assertEqual(result["status"], "in-section")
                        span = result["span"]
                        self.assertEqual(page[span["start"]:span["end"]], row["Quote"])
        dickens = dict(fixtures())["dickens"]
        passage = dickens["structured"]["marks"][-1][1]
        claim = "Book the First, Chapter II"
        locate = runs.sections.locate
        self.assertEqual(locate(headed("dickens", dickens["structured"]), claim, "", passage)["status"],
                         "unknown")
        # A separate diagnostic with the actual chapter text, never substitute it for the catalogue.
        book = headed("dickens", dickens["prose"])
        self.assertEqual(locate(book, claim, "", passage)["status"], "unknown")  # truncated chapter II

    def test_repeated_text_prefers_cited_section(self):
        phrase = "A passage in two places"
        page = f"## 1. Earlier\n{phrase}\n## 2. Target\n### 2.1 Detail\n{phrase}\n## 3. End"
        result = runs.sections.locate(page, "Section 2", "#section-2", phrase)
        self.assertEqual(result["status"], "in-section")
        self.assertTrue(result["also_elsewhere"])
        self.assertEqual(result["span"]["start"], page.rindex(phrase))

    def test_uncertain_locations_abstain(self):
        phrase = "An earlier quotation"
        page = f"## 1. Earlier\n{phrase}\n## 2. Target\nOther words.\n## 3. End"
        for claim, url in [("Section 2", "#section-1"), ("Section 2", "#unknown"),
                           ("Sections 1 and 2", ""), ("Section 2–3", ""), ("After Section 2", ""),
                           ("Chapter CIVIL", ""), ("", ""), ("Section 9", "")]:
            with self.subTest(claim=claim, url=url):
                self.assertEqual(runs.sections.locate(page, claim, url, phrase)["status"], "unknown")
        for text in [page + "\n## 2. Duplicate", page.split("## 3")[0], page.replace("Other words.", ""),
                     f"# Contents\n## 1. Example\n{phrase}\n# Body\n## 2. Target\nText\n## End",
                     f"```\n## 1. Example\n{phrase}\n```\n## 2. Target\nText\n## End"]:
            self.assertEqual(runs.sections.locate(text, "Section 2", "", phrase)["status"], "unknown")

    def test_book_scope_ends_before_sibling_appendix(self):
        phrase = "This sentence is in the appendix only."
        for title in ("## Appendix", "# Appendix", "## Contents\n## Appendix"):
            page = f"## Book I\n{title}\n### Chapter II\n{phrase}\n### Chapter III\n"
            result = runs.sections.locate(page, "Book I, Chapter II", "", phrase)
            self.assertEqual((result["status"], result["reason"]), ("unknown", "missing-heading"))
        flat = f"## Book I\n## Chapter II\n{phrase}\n## Chapter III\n"
        self.assertEqual(runs.sections.locate(flat, "Book I, Chapter II", "", phrase)["status"], "in-section")
        nested = f"## Book I\n### Part A\n#### Chapter II\n{phrase}\n#### Chapter III\n"
        self.assertEqual(runs.sections.locate(nested, "Book I, Chapter II", "", phrase)["status"], "in-section")

    def test_chapter_numbers_and_books(self):
        phrase = "A distinct chapter passage"
        page = (f"# Book I\n## Chapter II\n{phrase}\n# Book II\n## Chapter 2\nOther text.\n## Chapter 3\n")
        self.assertEqual(runs.sections.locate(page, "Chapter II", "", phrase)["status"], "unknown")
        result = runs.sections.locate(page, "Book the Second, Chapter II", "", phrase)
        self.assertEqual(result["found"], ["book 1 chapter 2"])
        self.assertEqual(runs.sections.locate(page, "Book the First", "#chap02", phrase)["status"], "in-section")

    def test_examples_and_lowercase_articles_do_not_create_alerts(self):
        phrase = "A passage in another place"
        page = f"## Section A\nFirst text\n## Section B\n{phrase}\n## End"
        result = runs.sections.locate(page, "In this section a reader writes", "", phrase)
        self.assertEqual(result["status"], "unknown")
        fenced = page.replace(phrase, f"```\n{phrase}\n```")
        self.assertEqual(runs.sections.locate(fenced, "Section A", "", phrase)["status"], "unknown")

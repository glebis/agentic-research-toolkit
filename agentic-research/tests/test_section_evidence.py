"""Location regressions using the frozen evidence answers and compact source headings."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from agentic_research import retrieval, runs, sections
from test_runs import run_cmd

FIX = Path(__file__).parent / "fixtures" / "evidence-replay"
FUNCTIONS = """## 2.4. Extensions
#### 2.4.4. length() Function Extension
Length is measured in characters.
#### 2.4.5. count() Function Extension
Count the nodes.
#### 2.4.6. match() Function Extension
The match() function extension provides a way to check a string.
#### 2.4.7. search() Function Extension
The search() function extension provides a way to check a substring.
#### 2.4.8. value() Function Extension
A value is returned.
#### 2.4.9. Examples
"""


def claims(case):
    return json.loads((FIX / (case + ".json")).read_text(encoding="utf-8"))["claims"]


class SectionEvidence(unittest.TestCase):
    def test_function_locations(self):
        for arm in ("prose", "structured"):
            for item in claims("6-" + arm):
                claim, url = item["claim"], item["url"]
                if "«" in claim:
                    if arm == "prose":
                        quote = claim.split("«")[1].split("»")[0]
                        self.assertEqual(sections.locate(FUNCTIONS, claim, url, quote)["status"], "elsewhere")
                else:
                    self.assertEqual(sections.definition_warning(FUNCTIONS, claim, url)["reason"],
                                     "function-heading-mismatch")

    def test_ambiguous_definition_abstains(self):
        for claim in ("The match() function in Section 2.4.6 requires a string.",
                      "Section 2.4.7 compares match() and search().",
                      "After Section 2.4.7 the match() function requires a string.",
                      "The match() function in Section 2.4.7 requires search().",
                      "In Section 2.4.7.3 the match() function requires a string. See Section 2.4.5."):
            self.assertIsNone(sections.definition_warning(FUNCTIONS, claim, ""))
        claim = "In Section 2.4.7 the match() function requires a string."
        for page in (FUNCTIONS + FUNCTIONS, FUNCTIONS.split("#### 2.4.8")[0],
                     FUNCTIONS.replace("a substring", "match"), "# Contents\n" + FUNCTIONS):
            self.assertIsNone(sections.definition_warning(page, claim, ""))

    def test_chapter_sequence(self):
        book = "## I The Old Sea-dog\nI remember him as if it were yesterday,\n## II Black Dog\nOther text\n## III The Black Spot\nEnd"
        row = claims("1-structured")[1]
        quote = "I remember him as if it were yesterday,"
        for page, status in [(book, "elsewhere"), (book.replace("III ", "VII "), "unknown")]:
            self.assertEqual(sections.locate(page, row["claim"], row["url"], quote)["status"], status)

    def test_chapter_page_requires_corroboration(self):
        text = "Dorothy had only one other dress, but that"
        page = "# Oz/Chapter 3\n" + text
        url = "https://example.org/wiki/Oz/Chapter_3"
        self.assertEqual(sections.locate(page, "Chapter IV", url, text)["status"], "elsewhere")
        self.assertEqual(sections.locate(page, "Chapter III", url, text)["status"], "in-section")
        for other, link in [(page, url+"1"), (page+"\n## Other", url), (page+text, url),
                            (page.replace(text, "```\n"+text+"\n```"), url)]:
            self.assertEqual(sections.locate(other, "Chapter IV", link, text)["status"], "unknown")

    def test_advisories_require_intact_structure_and_never_change_verdicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = json.loads((FIX / "6-structured.json").read_text(encoding="utf-8"))
            src = Path(tmp) / "claims.json"
            src.write_text(case["answer"], encoding="utf-8")
            run = Path(run_cmd("import", src, "--adapter", "structured-json", "--vault", tmp).strip())
            html = "".join(f"<h4>{line[5:]}</h4>" if line.startswith("#### ") else f"<p>{line}</p>"
                           for line in FUNCTIONS.splitlines())
            data = dict(markdown=FUNCTIONS.replace("#", "").replace("\n", " "), html=html)
            runs.fetch_run(str(run), 10, fetcher=lambda url, out: retrieval.save(url, out, data), pace=0)
            run_cmd("locate", run)
            warnings = run / "section-warnings.json"
            flags = json.loads(warnings.read_text())
            self.assertEqual(set(flags), {"O-001", "O-003"})
            rows = runs.parse_table((run / "claims.md").read_text(), "claims", runs.CLM_COLS)
            self.assertTrue(all(r["Verdict"] == "unjudged" for r in rows))
            self.assertTrue(all(r["Quote check"] == "no-quote" for r in rows if r["ID"] in flags))
            sidecar, = run.rglob("*.structure.json")
            doc = json.loads(sidecar.read_text())
            doc["text"] += "changed"
            sidecar.write_text(json.dumps(doc))
            run_cmd("locate", run)
            self.assertEqual(json.loads(warnings.read_text()), {})

    def test_fragment_does_not_decide_section_support(self):
        phrase = "The match() function extension provides a way to"
        for section, anchor in [("2.4.6", "name-match"), ("2.4.7", "name-other"),
                                ("2.4.7", "section-2.4.6")]:
            result = sections.locate(FUNCTIONS, "Section " + section, "#" + anchor, phrase)
            self.assertEqual(result["status"], "unknown")
        result = sections.locate(FUNCTIONS, "Section 2.4.7", "#name-match", phrase)
        self.assertEqual(result["fragment"], "unverified")
        self.assertEqual(result["found"], ["section 2.4.6"])

import contextlib
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import layout, pictures, stage
from agentic_research.cli import main

try:
    layout.chrome()
    HAS_CHROME = True
except layout.LayoutError:
    HAS_CHROME = False

EXAMPLE = ROOT / "examples" / "electricity-prices-europe"
COVER = '<style>:root{--mark:#123456}</style><header class="cover"><h1>What now?</h1></header>'
END = "<section><h2>Record</h2>{{record}}</section><section><h2>Sources</h2>{{sources}}</section>"
CITED = "<section><h2>Prices</h2><p>It cost 28 cents.{{cite: price-eu}}</p></section>"


class StageTests(unittest.TestCase):
    def setUp(self):
        self.doc = stage.load(EXAMPLE / "findings.json")

    def build(self, middle=CITED, cover=COVER, end=END):
        return stage.build(cover + middle + end, self.doc, EXAMPLE)

    def refuses(self, message, *args, **kwargs):
        with self.assertRaisesRegex(ValueError, message):
            self.build(*args, **kwargs)

    def test_example_builds_into_one_file(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            out = Path(tmp) / "out.html"
            self.assertEqual(main(["stage", str(EXAMPLE / "staged.html"), str(EXAMPLE / "findings.json"), str(out)]), 0)
            html = out.read_text(encoding="utf-8")
        self.assertTrue(all("human review" in line for line in err.getvalue().splitlines()), err.getvalue())
        self.assertNotIn("{{", html)
        self.assertNotRegex(html, r'src="(?!data:)')
        self.assertIn("<title>What should a household budget for electricity?</title>", html)
        self.assertIn('id="fig-average"', html)
        self.assertEqual(html.count('data-kind="supported"'), len(self.doc.claims))

    @unittest.skipUnless(HAS_CHROME, "Chrome is not installed")
    def test_words_on_the_cover_stay_readable_in_every_window(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            out = Path(tmp) / "out.html"
            main(["stage", str(EXAMPLE / "staged.html"), str(EXAMPLE / "findings.json"), str(out)])
            readable = {r["kind"] for r in layout.merge(layout.inspect(out))}
            out.write_text(out.read_text(encoding="utf-8").replace("cover.classList.toggle('backed'", "cover.classList.toggle('off'"), encoding="utf-8")
            unbacked = {r["kind"]: r["views"] for r in layout.merge(layout.inspect(out))}
        self.assertNotIn("unreadable text", readable)
        self.assertIn("square window", unbacked["unreadable text"])

    def test_every_citation_leads_to_a_listed_source(self):
        html, _ = self.build()
        self.assertIn('href="#src-1"', html)
        self.assertIn('id="src-1"', html)
        self.assertIn("a person has yet to confirm", html)

    def test_a_bare_ledger_works(self):
        self.doc = stage.load(EXAMPLE / "evidence.json")
        self.assertIn('id="claim-price-eu"', self.build()[0])

    def test_refuses_what_would_break_the_evidence(self):
        self.refuses("unknown claim 'nope'", "<p>{{cite: nope}}</p>")
        self.refuses("unknown figure", "<p>{{figure: nope}}</p>")
        self.refuses("cites no claim", "<p>Words</p>")
        self.refuses("add {{sources}}", end="")
        self.refuses("unknown or empty slot", CITED + "{{chart: average}}")

    def test_refuses_unsafe_or_broken_markup(self):
        self.refuses("remove <script>", CITED + "<script>1</script>")
        self.refuses("remove onclick", CITED + '<p onclick="x()">a</p>')
        self.refuses("HTTPS URL required", CITED + '<a href="javascript:alert">a</a>')
        self.refuses("exactly one <h1>", CITED + "<h1>Again</h1>")
        self.refuses("closes <b>", CITED + "<p><b>a</p>")
        self.refuses("relative path", CITED + '<figure><img src="https://example.com/a.png" alt="a"><figcaption>b</figcaption></figure>')
        self.refuses("alt is required", CITED + '<img src="pictures/meter.jpg">')
        self.refuses("can't load other styles", CITED + "<style>@import 'x.css';</style>")

    def test_reviews_what_a_reader_would_miss(self):
        _, reviews = self.build(CITED + "<section><h2>Loose</h2><p>It fell by 12.</p></section>"
                                '<figure><img src="pictures/meter.jpg" alt="A meter"></figure>', COVER.replace("--mark", "--x"), "{{sources}}")
        text = "\n".join(reviews)
        for part in ("section 'Loose' has figures and no source", "pictures/meter.jpg: no credit", "no <style> sets --mark",
                     "no {{record}}", "the answer rests on claim price-ie"):
            self.assertIn(part, text)

    def test_marks_are_counted_and_described(self):
        html = stage.marks("2 on, 3 other | two & three")
        self.assertEqual(html.count("<i "), 5)
        self.assertIn('aria-label="two &amp; three"', html)
        for bad in ("2 on", "2 blue | a", "x | a", "900 | a"):
            with self.assertRaises(ValueError):
                stage.marks(bad)

    def test_a_passage_is_never_read_as_markup_or_a_slot(self):
        claim = self.doc.claims["price-eu"]
        claim["evidence"][0]["excerpt"] = '<img src="x"> {{cite: nope}}'
        self.assertIn("&lt;img src=&quot;x&quot;&gt; {{cite: nope}}", self.build()[0])

    def test_webp_sizes(self):
        lossy = b"RIFF\0\0\0\0WEBPVP8 " + b"\0" * 10 + struct.pack("<HH", 640, 360)
        lossless = b"RIFF\0\0\0\0WEBPVP8L\0\0\0\0\x2f" + struct.pack("<I", 639 | 359 << 14) + b"\0" * 8
        extended = b"RIFF\0\0\0\0WEBPVP8X" + b"\0" * 8 + (639).to_bytes(3, "little") + (359).to_bytes(3, "little")
        for raw in (lossy, lossless, extended):
            self.assertEqual(pictures.measure(raw, "a"), ("image/webp", 640, 360))

    def test_layout_check_fixes_the_height_of_the_screen(self):
        page = '<style>a{height:100svh;top:max(1vh,2px);src:url(data:x;base64,9vh)}</style><p style="height:50vh">100vh</p>'
        self.assertEqual(layout.with_height(page, 900),
                         '<style>a{height:900px;top:max(9px,2px);src:url(data:x;base64,9vh)}</style><p style="height:450px">100vh</p>')


if __name__ == "__main__":
    unittest.main()

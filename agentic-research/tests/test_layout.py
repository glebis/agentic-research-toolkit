import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import layout
from agentic_research.cli import main

try:
    layout.chrome()
    HAS_CHROME = True
except layout.LayoutError:
    HAS_CHROME = False

STYLE = "<style>body{margin:20px;font:16px/1.5 sans-serif;color:#111}</style>"


def page(body, style=""):
    return f"<!doctype html><html><head><meta charset='utf-8'>{STYLE}<style>{style}</style></head><body>{body}</body></html>"


class PlainTests(unittest.TestCase):
    def test_relative_files_resolve_from_the_page_folder(self):
        out = layout.with_base("<html><head><title>x</title></head></html>", Path("/tmp"))
        self.assertIn('<head><base href="file:///', out)
        own = '<head><base href="https://example.com/"></head>'
        self.assertEqual(layout.with_base(own, Path("/tmp")), own)

    def test_one_row_per_fault_with_errors_first(self):
        small = {"level": "review", "kind": "tiny text", "text": "a", "detail": "8px"}
        wide = {"level": "error", "kind": "sideways scroll", "text": "b", "detail": "40px"}
        rows = layout.merge({"desktop": [small], "phone": [small, wide]})
        self.assertEqual([(r["kind"], r["views"]) for r in rows],
                         [("sideways scroll", ["phone"]), ("tiny text", ["desktop", "phone"])])

    def test_without_chrome_the_page_is_reported_as_unchecked(self):
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"CHROME_BIN": "/nowhere/chrome"}), contextlib.redirect_stderr(err):
            self.assertEqual(main(["layout", __file__]), 1)
        self.assertIn("was not checked", err.getvalue())


@unittest.skipUnless(HAS_CHROME, "Chrome is not installed")
class ChromeTests(unittest.TestCase):
    def rows(self, html, shots=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.html"
            path.write_text(html, encoding="utf-8")
            found = layout.merge(layout.inspect(path, shots))
        return {r["kind"]: r for r in found}

    def test_planted_faults_are_found(self):
        rows = self.rows(page(
            '<div style="width:600px">A table that is too wide for a phone</div>'
            '<div style="position:relative;height:30px"><span style="position:absolute;left:0">Denmark leads</span>'
            '<b style="position:absolute;left:10px">Finland follows</b></div>'
            '<div style="width:80px;overflow:hidden;white-space:nowrap">This sentence is cut short</div>'
            '<p style="font-size:7px">Small print</p><p style="color:#bbb">Pale words</p>'
            '<a href="#gone">[4]</a><img src="missing.png" alt="A chart">'))
        self.assertEqual(rows.keys(), {"sideways scroll", "overlapping text", "cut-off text", "tiny text",
                                       "weak contrast", "dead link", "missing image"})
        self.assertEqual(rows["sideways scroll"]["views"], ["phone", "small phone"])
        self.assertEqual(rows["tiny text"]["views"], list(layout.VIEWS))

    def test_deliberate_patterns_pass(self):
        rows = self.rows(page(
            '<a href="#s1">[1]</a><p id="s1">Source</p>'
            '<div style="overflow-x:auto"><div style="width:900px">A table that scrolls inside its own box</div></div>'
            '<div style="position:absolute;width:1px;height:1px;overflow:hidden">Read aloud only</div>'
            '<div style="position:relative"><span aria-hidden="true" style="position:absolute;font-size:80px;opacity:.1">1</span><h2>Heading</h2></div>'
            '<svg width="200" height="60"><g class="tip"><text x="10" y="30">Hidden label</text></g><text x="12" y="30">Shown label</text></svg>',
            ".tip{display:none}"))
        self.assertEqual(rows, {})

    def test_a_line_behind_a_label_is_not_its_background(self):
        svg = '<svg width="300" height="60"><line x1="0" x2="300" y1="25" y2="25" stroke="#ddd" stroke-width="9"/><text x="10" y="30" fill="#932c24">Denmark</text></svg>'
        self.assertEqual(self.rows(page(svg)), {})

    def test_labels_inside_a_chart_are_measured(self):
        svg = '<svg width="300" height="60"><rect width="300" height="60" fill="#c98"/><text x="10" y="30" fill="#fff">Germany</text><text x="30" y="32" fill="#000">Estonia</text></svg>'
        self.assertEqual(self.rows(page(svg)).keys(), {"overlapping text", "weak contrast"})

    def test_print_rules_apply_only_to_the_print_view(self):
        rows = self.rows(page("<p class='a'>Words</p>", "@media print{.a{width:900px;background:#eee}}"))
        self.assertEqual(rows["sideways scroll"]["views"], ["print"])

    def test_print_uses_the_paper_width_and_not_the_phone_rules(self):
        wide = "<p class='a'>Words</p>"
        style = "@page{size:A4;margin:16mm} @media (max-width:720px){.a{width:2000px}} @media print{.a{width:670px}}"
        self.assertNotIn("print", self.rows(page(wide, "body{margin:0}" + style))["sideways scroll"]["views"])
        rows = self.rows(page(wide, "body{margin:0} @page{size:A5;margin:16mm} @media print{.a{width:670px}}"))
        self.assertEqual(rows["sideways scroll"]["views"], ["print"])

    PICTURE = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1000 700' preserveAspectRatio='xMaxYMid slice'><path d='M0 0H1000V700H0Z' fill='%23c32c1c'/>{}</svg>"

    def cover(self, shape, words="A title over a picture", style=""):
        src = "data:image/svg+xml," + self.PICTURE.format(shape).replace("#", "%23").replace("<", "%3C").replace(">", "%3E")
        return page(f'<div class="c"><img src="{src}" alt=""><p><span>{words}</span></p></div>',
                    "body{margin:0}.c{position:relative;height:100vh}img{position:absolute;width:100%;height:100%;object-fit:cover}"
                    "p{position:absolute;left:20px;top:200px;margin:0;font:700 40px/1.2 sans-serif;color:#fff}" + style)

    def test_words_lost_in_a_picture_are_found_and_a_backed_line_passes(self):
        leg = "<path d='M0 0H400V700H0Z' fill='white'/>"
        row = self.rows(self.cover(leg))["unreadable text"]
        self.assertEqual(row["level"], "error")
        self.assertIn("desktop", row["views"])
        self.assertEqual(self.rows(self.cover(leg, style="span{background:#c32c1c}")), {})

    def test_a_thin_line_behind_words_passes(self):
        self.assertEqual(self.rows(self.cover("<path d='M0 235H1000' stroke='white' stroke-width='2'/>")), {})

    def test_rules_about_the_windows_shape_see_the_window(self):
        rows = self.rows(page("<p class='a'>Words</p><div style='height:3000px'></div>", "@media (min-aspect-ratio:1/1){.a{width:3000px}}"))
        self.assertEqual(rows["sideways scroll"]["views"],
                         ["desktop", "phone sideways", "tablet sideways", "square window", "low window", "wide screen"])

    def test_a_long_page_is_saved_in_readable_pieces(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "page-phone-9.png").write_bytes(b"old")
            self.rows(page("<p style='height:3000px'>Top</p><p>End</p>"), tmp)
            names = {p.name for p in Path(tmp).iterdir()}
            self.assertEqual({n for n in names if n.endswith(("-2.png", "-3.png", "-9.png"))},
                             {"page-desktop-2.png", "page-desktop-3.png", "page-phone-2.png", "page-phone-3.png"})
            self.assertLessEqual({"page-desktop-1.png", "page-phone-1.png", "page-square-window-1.png", "page-print.pdf"}, names)

    def test_page_script_text_cannot_end_the_wrapper(self):
        self.assertEqual(self.rows(page("<p>Fine</p><script>var a = '<\\/script>%s';</script>")), {})

    def test_cli_exit_codes_json_and_pictures(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.html"
            path.write_text(page('<a href="#gone">[4]</a>'), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(main(["layout", str(path), "--json", "--shots", str(Path(tmp) / "shots")]), 1)
            self.assertEqual(json.loads(out.getvalue())[0]["kind"], "dead link")
            self.assertEqual(len(list((Path(tmp) / "shots").iterdir())), len(layout.VIEWS))
            with mock.patch.object(layout.settings, "get", return_value="warn"), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["layout", str(path)]), 0)
            self.assertIn("review: 1 layout fault to fix", err.getvalue())
            self.assertNotIn("No layout faults", out.getvalue())
            path.write_text(page("<p>Fine</p>"), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["layout", str(path)]), 0)


if __name__ == "__main__":
    unittest.main()

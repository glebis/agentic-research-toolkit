import contextlib
import io
import json
import os
import re
import stat
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from agentic_research import layout, pictures, report
from agentic_research.cli import main

try:
    layout.chrome()
    HAS_CHROME = True
except layout.LayoutError:
    HAS_CHROME = False

EXAMPLE = ROOT / "examples" / "electricity-prices-europe"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 120"><path d="M0 0H9V9Z"/>%s</svg>'
PNG = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 30, 40) + b"\x08\x02\0\0\0"
JPG = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x0b\x08" + struct.pack(">HH", 40, 30) + b"\x01\x01\x11\x00\xff\xd9"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def spec(self, body=SVG % "", name="c.svg", **more):
        (self.dir / name).write_bytes(body if isinstance(body, bytes) else body.encode())
        return {"schema": pictures.SCHEMA, "made_with": "Claude", "cover": {"file": name, "alt": "A <house>"}, **more}

    def refuse(self, message, data):
        with self.assertRaisesRegex(pictures.PictureError, message):
            pictures.build(data, self.dir)


class SpecTests(Base):
    def test_reads_the_real_type_and_size(self):
        for body, name, mime, size in ((SVG % "", "c.svg", "image/svg+xml", (90, 120)), (PNG, "c.jpg", "image/png", (30, 40)),
                                       (JPG, "c.png", "image/jpeg", (30, 40))):
            cover = pictures.build(self.spec(body, name), self.dir).cover
            self.assertTrue(cover.uri.startswith(f"data:{mime};base64,"))
            self.assertEqual((cover.width, cover.height), size)

    def test_refuses_drawings_that_carry_text_code_or_outside_files(self):
        for extra, message in (("<text>42%</text>", "words and numbers"), ("<script/>", "script"),
                               ('<image href="https://example.org/a.png"/>', "links to another file"),
                               ('<path fill="url(https://example.org/a)"/>', "loads another file")):
            self.refuse(message, self.spec(SVG % extra))

    def test_refuses_an_incomplete_or_heavy_spec(self):
        self.refuse("use an SVG", self.spec("GIF89a"))
        self.refuse("alt is required", {**self.spec(), "cover": {"file": "c.svg"}})
        self.refuse("made_with", {**self.spec(), "made_with": ""})
        self.refuse("focus", {**self.spec(), "cover": {"file": "c.svg", "alt": "a", "focus": "1%;color:red"}})
        self.refuse("add a cover", {"schema": pictures.SCHEMA, "made_with": "Claude"})
        self.refuse("unknown key", self.spec(covers=[]))
        self.refuse("shrink it", self.spec(PNG + b"0" * pictures.LIMIT, "c.png"))
        self.refuse("reference", self.spec(reference={"title": "x", "url": "javascript:alert(1)"}))


class RenderTests(Base):
    def test_example_shows_labelled_pictures_and_no_change_without_them(self):
        doc = report.load(EXAMPLE / "findings.json")
        page = report.render(doc, pics=pictures.load(EXAMPLE / "pictures.json"))
        self.assertEqual(page.count("<img "), 3)
        self.assertIn("Illustration: Codex", page)
        self.assertIn("hold no data", page)
        plain = report.render(doc)
        self.assertNotIn("<img ", plain)
        self.assertIn("<body>", plain)

    def test_the_sheet_leaves_most_of_the_cover_in_view(self):
        for style in report.STYLES:
            css = (ROOT / "templates" / f"{style}.html").read_text(encoding="utf-8")
            wide, phone = re.findall(r"\.covered\{[^}]*--over:(\.\d+)", css)[:2]
            self.assertLessEqual(0.66 * float(wide), 0.29)
            self.assertLessEqual(float(phone), 0.29)
            self.assertIn("filter:var(--print,grayscale(1))", css)

    def test_one_colour_replaces_the_black_and_reaches_the_accents_when_text_stays_readable(self):
        doc = report.load(EXAMPLE / "findings.json")
        for colour, names in (("#c32c1c", "covered tinted toned"), ("#f3bf27", "covered tinted")):
            page = report.render(doc, pics=pictures.build(self.spec(colour=colour), self.dir))
            self.assertIn(f'<body class="{names}" style="--tint:{colour}">', page)
        self.refuse("colour must look like", self.spec(colour="red;}"))

    def test_marked_groups_become_layers_and_keep_the_drawing_whole(self):
        layered = SVG.replace("%s", '<g data-drift="0 8"><path d="M1 1H2"/></g><g data-drift="0 -2.5"><path d="M3 3H4"/></g>')
        pics = pictures.build(self.spec(layered), self.dir)
        self.assertEqual([drift for _, drift in pics.cover.layers], [None, "0 8", "0 -2.5"])
        page = pictures.cover_html(pics)
        self.assertEqual((page.count("<img"), page.count("class=drift"), page.count('alt=""')), (3, 2, 2))
        self.assertIn("--drift:0% -2.5%", page)
        self.assertEqual(pictures.build(self.spec(), self.dir).cover.layers, [])
        self.refuse("two numbers", self.spec(SVG % '<g data-drift="0 90"/>'))
        self.refuse("everything after", self.spec(SVG % '<g data-drift="0 5"/><path d="M0 0H9"/>'))

    def test_text_is_escaped_and_the_source_is_credited(self):
        ref = {"title": "Plate <1>", "creator": "A. Name", "licence": "Public domain", "url": "https://example.org/", "borrowed": "the low horizon"}
        page = report.render(report.load(EXAMPLE / "findings.json"), pics=pictures.build(self.spec(reference=ref), self.dir))
        self.assertIn('alt="A &lt;house&gt;"', page)
        self.assertIn('Its look borrows the low horizon from <a href="https://example.org/"><i>Plate &lt;1&gt;</i></a> by A. Name (Public domain).', page)

    def test_a_section_picture_needs_its_section(self):
        row = [{"section": "Nowhere", "file": "c.svg", "alt": "a"}]
        pics = pictures.build(self.spec(sections=row), self.dir)
        with self.assertRaisesRegex(ValueError, "no section is called"):
            report.render(report.load(EXAMPLE / "findings.json"), pics=pics)
        shortlist = report.load(ROOT / "examples" / "search-api-shortlist" / "shortlist.json")
        with self.assertRaisesRegex(ValueError, "cover only"):
            report.render(shortlist, pics=pics)
        for style in report.STYLES:
            self.assertIn('class="cover"', report.render(shortlist, style, pics=pictures.build(self.spec(), self.dir)))


class EngraveTests(Base):
    def test_refuses_what_cannot_be_engraved(self):
        (self.dir / "a.svg").write_text(SVG % "<text>1</text>")
        with self.assertRaisesRegex(pictures.PictureError, "words and numbers"):
            pictures.engrave(self.dir / "a.svg", self.dir / "out")

    @unittest.skipUnless(HAS_CHROME, "needs Chrome")
    def test_two_lights_share_one_frame_and_repeat_exactly(self):
        drawing = self.dir / "a.svg"
        drawing.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 120"><circle cx="45" cy="60" r="30" fill="#999"/></svg>')
        day, lit = pictures.engrave(drawing, self.dir / "out", pictures.LIGHTS)
        self.assertEqual((day.name, lit.name), ("out-daylight.jpg", "out-backlit.jpg"))
        sizes = {pictures.measure(p.read_bytes(), p.name)[1:] for p in (day, lit)}
        self.assertEqual(len(sizes), 1)
        self.assertNotEqual(day.read_bytes(), lit.read_bytes())
        bare = pictures.engrave(drawing, self.dir / "bare", paper=False)[0]
        self.assertEqual(pictures.measure(bare.read_bytes(), bare.name)[1:], (1200, 1600))
        self.assertEqual(pictures.engrave(drawing, self.dir / "again")[0].read_bytes(), day.read_bytes())


@unittest.skipIf(os.name == "nt", "uses a shell script as the tool")
class MakeTests(Base):
    def tool(self, name, script):
        path = self.dir / "bin" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("#!/bin/sh\n" + script)
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
        (self.dir / "made.png").write_bytes(PNG)
        env = {"PATH": f"{path.parent}{os.pathsep}/usr/bin{os.pathsep}/bin", "HOME": str(self.dir), "OPENAI_API_KEY": "secret"}
        return mock.patch.dict(os.environ, env, clear=True)

    def test_codex_saves_a_picture_without_the_api_key(self):
        with self.tool("codex", '[ -z "$OPENAI_API_KEY" ] && cp "$HOME/made.png" picture.png\n'):
            self.assertEqual(pictures.available(), ["codex"])
            saved = pictures.make("codex", "a house", self.dir / "cover")
        self.assertEqual(saved.name, "cover.png")
        self.assertEqual(saved.read_bytes(), PNG)

    def test_the_tint_leaves_chart_labels_alone(self):
        # Charts use the class "ink" for their darkest labels; blending those with the paper would hide them.
        for name in ("tufte", "swiss"):
            page = (ROOT / "templates" / f"{name}.html").read_text(encoding="utf-8")
            for rule in re.findall(r"([^{}]*)\{[^{}]*mix-blend-mode", page):
                self.assertIn(".sheet .ink", rule)

    def test_antigravity_picture_is_fetched_from_its_conversation(self):
        script = 'd="$HOME/.gemini/antigravity-cli/brain/ab-1"; mkdir -p "$d"; cp "$HOME/made.png" "$d/x.jpg"; echo \'{"conversation_id":"ab-1"}\'\n'
        with self.tool("agy", script):
            self.assertEqual(pictures.make("antigravity", "a house", self.dir / "cover.jpg").name, "cover.png")

    def test_reported_success_without_a_picture_is_a_failure(self):
        with self.tool("codex", "echo Built-in image generation is unavailable; echo x > picture.png\n"):
            with self.assertRaisesRegex(pictures.PictureError, "made no picture .exit 0.*unavailable"):
                pictures.make("codex", "a house", self.dir / "cover")

    def test_the_command_lists_tools_and_explains_a_missing_one(self):
        out, err = io.StringIO(), io.StringIO()
        (self.dir / "p.txt").write_text("a house")
        with mock.patch.dict(os.environ, {"PATH": str(self.dir)}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["picture"]), 0)
            self.assertEqual(main(["picture", str(self.dir / "p.txt"), str(self.dir / "c"), "--with", "codex"]), 1)
        self.assertEqual(json.loads(out.getvalue()), {"available": []})
        self.assertIn("not installed", err.getvalue())


if __name__ == "__main__":
    unittest.main()

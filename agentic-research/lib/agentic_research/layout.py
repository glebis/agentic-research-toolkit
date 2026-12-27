"""Measure a finished HTML page in several window shapes and in print, in a local headless Chrome.

The print view applies the page's print rules at the width its paper and margins leave. Chrome
tests width queries against a fixed 740px or so when it prints, whatever the paper, so this does too.

It finds faults that can be measured: sideways scrolling, overlapping or cut-off text, missing
images, dead links inside the page, tiny text and weak contrast. It also takes a picture of the page
without its letters and compares every line of text with the pixels behind it, because a cover is
cropped differently in every window. It can't tell whether a page is
well designed or whether its content is right.
"""
import base64
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import settings
from .browser import _chrome

PROBE = Path(__file__).resolve().parents[2] / "templates" / "layout-probe.js"
VIEWS = {"desktop": (1280, 900), "phone": (390, 844), "print": (718, 1010),  # print: replaced by the page's own paper size
         "small phone": (360, 640), "phone sideways": (844, 390), "tablet": (820, 1180), "tablet sideways": (1080, 810),
         "square window": (892, 737), "low window": (1440, 640), "wide screen": (1920, 1080)}
FULL = ("desktop", "phone")  # saved from top to bottom; the other windows save their first screen
PIECE = 8000  # Chrome can't take a picture of any height
SLICE = 1400  # a taller picture is shrunk until its text can't be read
RESULT = re.compile(r'<pre id="layout-result">(.*?)</pre>', re.S)

WRAPPER = """<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#8a8a8a;overflow:hidden}iframe{border:0;display:block;background:#fff}
#layout-result{display:none}</style><iframe id="page"></iframe><script>
%(probe)s
const view = %(view)s
if (view.compare) readBlocks(view.compare).then(finish, e => finish({ failed: String(e && e.stack || e) }))
function finish(out) {
  const pre = document.createElement('pre'); pre.id = 'layout-result'; pre.textContent = JSON.stringify(out)
  document.body.append(pre)
}
const frame = document.getElementById('page')
frame.width = view.width; frame.height = view.height
frame.style.marginTop = -view.from + 'px'
frame.onload = async () => {
  let out
  try {
    const doc = frame.contentDocument
    if (view.name === 'print') frame.width = printLayout(doc)
    settleShape(doc)
    await Promise.race([doc.fonts.ready, new Promise(r => setTimeout(r, 3000))])
    await new Promise(r => setTimeout(r, 300))
    // Measure the whole page at once, so that every element can be hit-tested.
    const tall = Math.min(doc.documentElement.scrollHeight, 30000)
    frame.height = Math.max(view.height, tall)
    await new Promise(r => setTimeout(r, 100))
    if (view.bare) return hideLetters(doc)
    out = layoutProbe(doc, view.name === 'print' ? 9 : 10) // 9px prints at about 7pt
    out.width = frame.clientWidth
  } catch (e) { out = { failed: String(e && e.stack || e) } }
  finish(out)
}
if (!view.compare) frame.srcdoc = new TextDecoder().decode(Uint8Array.from(atob('%(page)s'), c => c.charCodeAt(0)))
</script>"""


class LayoutError(ValueError):
    pass


def chrome():
    try:
        return _chrome()
    except FileNotFoundError as exc:
        raise LayoutError(f"{exc}. The layout was not checked") from None


def _run(binary, work, *args):
    command = [binary, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--disable-extensions",
               "--disable-component-update", "--disable-background-networking", "--disable-sync",
               "--force-prefers-reduced-motion",  # an animation must not move between two looks at the page
               f"--user-data-dir={work / 'profile'}", *args]
    if hasattr(os, "geteuid") and os.geteuid() == 0:  # Chrome won't start its sandbox as root, for example in a container
        command.insert(1, "--no-sandbox")
    try:
        return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    except subprocess.TimeoutExpired:
        raise LayoutError("Chrome took longer than 90 seconds. The layout was not checked") from None


def with_base(page, folder):
    """Keep relative images and styles working when the page is opened from a temporary file."""
    if re.search(r"<base\s", page, re.I):
        return page
    tag = f'<base href="{html.escape(folder.resolve().as_uri() + "/", quote=True)}">'
    head = re.search(r"<head(\s[^>]*)?>", page, re.I) or re.search(r"<!doctype[^>]*>", page, re.I)
    at = head.end() if head else 0
    return page[:at] + tag + page[at:]


TALL = re.compile(r"url\([^)]*\)|(?<![\w.#-])(\d*\.?\d+)[sld]?vh\b")


def with_height(page, height):
    """Fix the screen's height in the styles. The page is measured in a frame as tall as itself, where
    a picture set to fill the screen would grow without end."""
    def fixed(style):
        return TALL.sub(lambda m: f"{float(m.group(1)) * height / 100:g}px" if m.group(1) else m.group(0), style.group(0))
    return re.sub(r"<style\b[^>]*>.*?</style>|\sstyle=\"[^\"]*\"", fixed, page, flags=re.S | re.I)


def inspect(path, shots=None):
    """Return {view: [finding]}. With `shots`, also save what a reader would see: screen-sized
    pictures from top to bottom for desktop and phone, the first screen of the other windows, and
    the printed pages as a PDF."""
    path = Path(path)
    page = with_base(path.read_text(encoding="utf-8"), path.parent)
    binary, probe = chrome(), PROBE.read_text(encoding="utf-8")
    wait = "--virtual-time-budget=8000"
    if shots:
        shots = Path(shots).resolve()
        shots.mkdir(parents=True, exist_ok=True)
        for old in shots.glob(f"{glob.escape(path.stem)}-*"):  # a shorter page must not keep old pictures
            if re.fullmatch(re.escape(path.stem) + r"-([a-z-]+-\d+\.png|print\.pdf)", old.name):
                old.unlink()
    work = Path(tempfile.mkdtemp(prefix="ar-layout-"))

    def saved(target):
        if not target.is_file():
            raise LayoutError(f"Chrome did not save {target.name}")

    def look(name):
        """One window: measure it, take its picture without letters, and compare the two."""
        width, height = VIEWS[name]
        room = work / name.replace(" ", "-")  # each Chrome needs a profile of its own
        room.mkdir()

        def run(size, start=0, *args, **more):
            out = room / "view.html"
            encoded = base64.b64encode(with_height(page, height).encode("utf-8")).decode("ascii")
            out.write_text(WRAPPER % {"probe": probe, "page": encoded, "view": json.dumps(
                {"name": name, "width": width, "height": height, "from": start, **more})}, encoding="utf-8")
            # Chrome windows are at least 500px wide; the grey strip beside a phone picture is outside the page.
            return _run(binary, room, f"--window-size={max(size[0], 500)},{size[1]}", wait, *args, out.as_uri())

        def measure(**more):
            done = run((width, height), 0, "--dump-dom", **more)
            match = RESULT.search(done.stdout)
            measured = json.loads(html.unescape(match.group(1))) if match else {"failed": done.stderr.strip()[-300:] or "no result"}
            if "failed" in measured:
                raise LayoutError(f"could not measure the {name} view: {measured['failed']}")
            return measured

        measured = measure()
        if not measured["texts"]:
            raise LayoutError(f"the {name} view shows no text, so there was nothing to check")
        end = min(measured["height"], 30000)
        pictures = []
        for start in range(0, end, PIECE - 200):  # the pieces overlap, so that no line is cut in two
            target = room / f"bare-{start}.png"
            run((measured["width"], max(min(PIECE, end - start), 200)), start, f"--screenshot={target}", bare=True)
            saved(target)
            pictures.append({"from": start, "src": "data:image/png;base64," + base64.b64encode(target.read_bytes()).decode("ascii")})
        found = measured["found"] + measure(compare={"blocks": measured["blocks"], "pictures": pictures})["found"]
        if shots and name != "print":
            last = end if name in FULL else height
            for n, start in enumerate(range(0, last, SLICE), 1):
                target = shots / f"{path.stem}-{name.replace(' ', '-')}-{n}.png"
                run((width, max(min(SLICE, last - start), 200)), start, f"--screenshot={target}")
                saved(target)
        return found

    try:
        with ThreadPoolExecutor(4) as pool:
            result = dict(zip(VIEWS, pool.map(look, VIEWS)))
        if shots:
            plain = work / "page.html"
            plain.write_text(page, encoding="utf-8")
            target = shots / f"{path.stem}-print.pdf"
            _run(binary, work, wait, "--no-pdf-header-footer", f"--print-to-pdf={target}", plain.as_uri())
            saved(target)
    finally:
        shutil.rmtree(work, ignore_errors=True)  # Chrome may still be closing its profile
    return result


def merge(result):
    """One row per fault, with the views it appears in; errors first."""
    rows = {}
    for view, found in result.items():
        for f in found:
            row = rows.setdefault((f["level"], f["kind"], f["text"]), {**f, "views": []})
            row["views"].append(view)
    return sorted(rows.values(), key=lambda r: (r["level"] != "error", r["kind"]))


def cmd_layout(a):
    rows = merge(inspect(a.page, a.shots))
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            where = "everywhere" if len(r["views"]) == len(VIEWS) else ", ".join(r["views"])
            print(f"{r['level']}: {r['kind']} ({where}): {r['text']} [{r['detail']}]")
        if a.shots:
            print(f"Pictures: {a.shots}")
    errors = sum(r["level"] == "error" for r in rows)
    if errors:
        found = f"{errors} layout fault{'s' if errors > 1 else ''} to fix"
        if settings.get("report.layout_check", a.page.parent) == "errors":
            raise LayoutError(found)
        print(f"review: {found}", file=sys.stderr)
    elif not a.json:
        print("No measurable layout faults." if not rows else "No layout faults; look at the review lines.",
              "This says nothing about design quality or content.")


def register(sub):
    p = sub.add_parser("layout", help="measure a finished HTML page in several window shapes and in print, and check that every line can be read (needs Chrome)")
    p.add_argument("page", type=Path)
    p.add_argument("--shots", type=Path, help="save pictures of the page in each window, and the print as PDF, in this folder")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_layout)

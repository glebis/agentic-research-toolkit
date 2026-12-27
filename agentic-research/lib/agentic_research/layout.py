"""Measure a finished HTML page at desktop, phone and print width, in a local headless Chrome.

The print view applies the page's print rules at the width its paper and margins leave. Chrome
tests width queries against a fixed 740px or so when it prints, whatever the paper, so this does too.

It finds faults that can be measured: sideways scrolling, overlapping or cut-off text, missing
images, dead links inside the page, tiny text and weak contrast. It can't tell whether a page is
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
from pathlib import Path

from . import settings
from .browser import _chrome

PROBE = Path(__file__).resolve().parents[2] / "templates" / "layout-probe.js"
VIEWS = {"desktop": (1280, 900), "phone": (390, 844), "print": (718, 1010)}  # print: replaced by the page's own paper size
SLICE = 1400  # a taller picture is shrunk until its text can't be read
RESULT = re.compile(r'<pre id="layout-result">(.*?)</pre>', re.S)

WRAPPER = """<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#8a8a8a;overflow:hidden}iframe{border:0;display:block;background:#fff}
#layout-result{display:none}</style><iframe id="page"></iframe><script>
%(probe)s
const view = %(view)s, frame = document.getElementById('page')
frame.width = view.width; frame.height = view.height
frame.style.marginTop = -view.from + 'px'
frame.onload = async () => {
  let out
  try {
    const doc = frame.contentDocument
    if (view.name === 'print') frame.width = printLayout(doc)
    await Promise.race([doc.fonts.ready, new Promise(r => setTimeout(r, 3000))])
    await new Promise(r => setTimeout(r, 300))
    // Measure the whole page at once, so that every element can be hit-tested.
    const tall = Math.min(doc.documentElement.scrollHeight, 30000)
    frame.height = Math.max(view.height, tall)
    await new Promise(r => setTimeout(r, 100))
    out = layoutProbe(doc, view.name === 'print' ? 9 : 10) // 9px prints at about 7pt
  } catch (e) { out = { failed: String(e && e.stack || e) } }
  const pre = document.createElement('pre'); pre.id = 'layout-result'; pre.textContent = JSON.stringify(out)
  document.body.append(pre)
}
frame.srcdoc = new TextDecoder().decode(Uint8Array.from(atob('%(page)s'), c => c.charCodeAt(0)))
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
    pictures from top to bottom for desktop and phone, and the printed pages as a PDF."""
    path = Path(path)
    page = with_base(path.read_text(encoding="utf-8"), path.parent)
    binary, probe = chrome(), PROBE.read_text(encoding="utf-8")
    result, wait = {}, "--virtual-time-budget=8000"
    if shots:
        shots = Path(shots).resolve()
        shots.mkdir(parents=True, exist_ok=True)
        for old in shots.glob(f"{glob.escape(path.stem)}-*"):  # a shorter page must not keep old pictures
            if re.fullmatch(re.escape(path.stem) + r"-((desktop|phone)-\d+\.png|print\.pdf)", old.name):
                old.unlink()
    work = Path(tempfile.mkdtemp(prefix="ar-layout-"))

    def wrapper(name, start=0):
        width, height = VIEWS[name]
        out = work / "view.html"
        encoded = base64.b64encode(with_height(page, height).encode("utf-8")).decode("ascii")
        out.write_text(WRAPPER % {"probe": probe, "page": encoded, "view": json.dumps(
            {"name": name, "width": width, "height": height, "from": start})}, encoding="utf-8")
        return out.as_uri()

    def saved(target):
        if not target.is_file():
            raise LayoutError(f"Chrome did not save {target.name}")

    try:
        for name, (width, height) in VIEWS.items():
            # Chrome windows are at least 500px wide; the grey strip beside a phone picture is outside the page.
            done = _run(binary, work, f"--window-size={max(width, 500)},{height}", wait, "--dump-dom", wrapper(name))
            match = RESULT.search(done.stdout)
            measured = json.loads(html.unescape(match.group(1))) if match else {"failed": done.stderr.strip()[-300:] or "no result"}
            if "failed" in measured:
                raise LayoutError(f"could not measure the {name} view: {measured['failed']}")
            if not measured["texts"]:
                raise LayoutError(f"the {name} view shows no text, so there was nothing to check")
            result[name] = measured["found"]
            if shots and name != "print":
                for n, start in enumerate(range(0, min(measured["height"], 30000), SLICE), 1):
                    target = shots / f"{path.stem}-{name}-{n}.png"
                    tall = max(min(SLICE, measured["height"] - start), 200)
                    _run(binary, work, f"--window-size={max(width, 500)},{tall}", wait, f"--screenshot={target}", wrapper(name, start))
                    saved(target)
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
            print(f"{r['level']}: {r['kind']} ({', '.join(r['views'])}): {r['text']} [{r['detail']}]")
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
    p = sub.add_parser("layout", help="measure a finished HTML page at desktop, phone and print width (needs Chrome)")
    p.add_argument("page", type=Path)
    p.add_argument("--shots", type=Path, help="save pictures of the desktop and phone views, and the print as PDF, in this folder")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_layout)

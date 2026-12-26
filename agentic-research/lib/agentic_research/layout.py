"""Measure a finished HTML page at desktop, phone and print width, in a local headless Chrome.

It finds faults that can be measured: sideways scrolling, overlapping or cut-off text, missing
images, dead links inside the page, tiny text and weak contrast. It can't tell whether a page is
well designed or whether its content is right.
"""
import base64
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .browser import _chrome

PROBE = Path(__file__).resolve().parents[2] / "templates" / "layout-probe.js"
# A4 is 794px wide at 96dpi; print is measured inside 15mm margins.
VIEWS = {"desktop": (1280, 900), "phone": (390, 844), "print": (680, 1010)}
RESULT = re.compile(r'<pre id="layout-result">(.*?)</pre>', re.S)

WRAPPER = """<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#fff}iframe{border:0;display:block}
#layout-result{display:none}</style><iframe id="page"></iframe><script>
%(probe)s
const view = %(view)s, frame = document.getElementById('page')
frame.width = view.width; frame.height = view.height
frame.onload = async () => {
  let out
  try {
    const doc = frame.contentDocument
    if (view.name === 'print') {
      for (const sheet of doc.styleSheets) {
        const media = sheet.media.mediaText
        if (/\\bprint\\b/.test(media)) sheet.media.mediaText = 'all'
        let rules; try { rules = sheet.cssRules } catch (e) { continue }
        const visit = list => { for (const rule of list) {
          if (rule.type === CSSRule.MEDIA_RULE) {
            const m = rule.media.mediaText
            if (/\\bprint\\b/.test(m)) rule.media.mediaText = 'all'
            else if (/\\bscreen\\b/.test(m)) rule.media.mediaText = 'not all'
          }
          if (rule.cssRules) visit(rule.cssRules)
        } }
        visit(rules)
      }
    }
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


def inspect(path, shots=None):
    """Return {view: [finding]}. With `shots`, also save a picture of each view there."""
    path = Path(path)
    page = with_base(path.read_text(encoding="utf-8"), path.parent)
    binary, probe = chrome(), PROBE.read_text(encoding="utf-8")
    result = {}
    work = Path(tempfile.mkdtemp(prefix="ar-layout-"))
    try:
        for name, (width, height) in VIEWS.items():
            wrapper = work / f"{name}.html"
            wrapper.write_text(WRAPPER % {
                "probe": probe, "view": json.dumps({"name": name, "width": width, "height": height}),
                "page": base64.b64encode(page.encode("utf-8")).decode("ascii")}, encoding="utf-8")
            size, wait = f"--window-size={max(width, 500)},{height}", "--virtual-time-budget=8000"
            done = _run(binary, work, size, wait, "--dump-dom", wrapper.as_uri())
            match = RESULT.search(done.stdout)
            measured = json.loads(html.unescape(match.group(1))) if match else {"failed": done.stderr.strip()[-300:] or "no result"}
            if "failed" in measured:
                raise LayoutError(f"could not measure the {name} view: {measured['failed']}")
            if not measured["texts"]:
                raise LayoutError(f"the {name} view shows no text, so there was nothing to check")
            result[name] = measured["found"]
            if shots:
                Path(shots).mkdir(parents=True, exist_ok=True)
                target = (Path(shots) / f"{path.stem}-{name}.png").resolve()
                tall = min(max(measured["height"], height), 12000)
                _run(binary, work, f"--window-size={max(width, 500)},{tall}", wait, f"--screenshot={target}", wrapper.as_uri())
                if not target.is_file():
                    raise LayoutError(f"Chrome saved no picture of the {name} view")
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
        raise LayoutError(f"{errors} layout fault{'s' if errors > 1 else ''} to fix")
    if not a.json:
        print("No measurable layout faults." if not rows else "No layout faults; look at the review lines.",
              "This says nothing about design quality or content.")


def register(sub):
    p = sub.add_parser("layout", help="measure a finished HTML page at desktop, phone and print width (needs Chrome)")
    p.add_argument("page", type=Path)
    p.add_argument("--shots", type=Path, help="save a picture of each view in this folder")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_layout)

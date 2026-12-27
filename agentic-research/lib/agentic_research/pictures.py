"""Optional cover and section illustrations for a report, and the command that has one generated.

`pictures.json` says which files to show, what each one depicts, who made it and what its look was
borrowed from. The files are embedded, so a report stays one HTML file. Pictures are labelled as
illustrations: a report's facts are in its text, tables and charts, never in a picture.
"""
import base64
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html import escape
from pathlib import Path

from . import layout
from .shortlist import read_json
from .urls import check_url

SCHEMA = "agentic-research/pictures@1"
LIMIT = 2_000_000  # bytes per picture; a report is one file that people send around
HEAVY = 900_000
WIDE = 2000  # pixels; enough for a cover that spans the page
FOCUS = re.compile(r"\d{1,3}% \d{1,3}%")
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
DRIFT = re.compile(r"-?\d{1,2}(\.\d)? -?\d{1,2}(\.\d)?")
SVG = "{http://www.w3.org/2000/svg}"
PAPER = 0.99  # the page's luminance
KEYS = {"schema", "idea", "style", "colour", "made_with", "reference", "cover", "sections"}


class PictureError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise PictureError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


@dataclass
class Picture:
    uri: str
    width: int
    height: int
    alt: str
    focus: str
    layers: list  # (uri, drift) from back to front; empty for a picture in one piece


@dataclass
class Pictures:
    data: dict
    cover: Picture
    sections: dict  # heading: Picture


def _svg_size(raw, name):
    """The drawing's proportions. An embedded SVG can't load anything else, so refuse one that tries."""
    require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, f"{name}: remove the DOCTYPE from the SVG")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise PictureError(f"{name}: not a readable SVG ({exc})") from None
    require(root.tag == "{http://www.w3.org/2000/svg}svg", f'{name}: the root must be <svg xmlns="http://www.w3.org/2000/svg">')
    for node in root.iter():
        tag = str(node.tag).rsplit("}", 1)[-1]
        require(tag not in ("script", "foreignObject"), f"{name}: remove <{tag}> from the SVG")
        require(tag not in ("text", "textPath"), f"{name}: words and numbers belong on the page, so remove <{tag}> from the picture")
        for key, value in node.attrib.items():
            if key.rsplit("}", 1)[-1] == "href":
                require(value.startswith(("#", "data:image/")), f"{name}: the SVG links to another file ({value[:60]})")
    require(not re.search(rb"@import|url\(\s*['\"]?\s*(?:https?:|//|file:)", raw, re.I), f"{name}: the SVG loads another file")
    try:
        _, _, width, height = (float(v) for v in re.split(r"[\s,]+", root.get("viewBox", "").strip()))
    except ValueError:
        raise PictureError(f"{name}: the SVG needs a viewBox") from None
    return round(width), round(height)


def _uri(mime, raw):
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _layers(raw, name):
    """Split a drawing at its top-level groups with data-drift="ACROSS DOWN", in percent of the picture."""
    root = ET.fromstring(raw)
    moving = [n for n in root if n.get("data-drift") is not None]
    if not moving:
        return []
    ET.register_namespace("", SVG[1:-1])
    shared = [n for n in root if n.tag == SVG + "defs"]
    rest = [n for n in root if n not in shared]
    first = rest.index(moving[0])
    require(all(n in moving for n in rest[first:]), f"{name}: put everything after the first data-drift group into such a group too")
    layers = []
    for group, drift in [(rest[:first], None), *(([n], n.get("data-drift")) for n in moving)]:
        if drift is not None:
            require(DRIFT.fullmatch(drift) and max(abs(float(v)) for v in drift.split()) <= 12,
                    f'{name}: data-drift must be two numbers from -12 to 12, such as "0 8"')
        sheet = ET.Element(root.tag, root.attrib)
        sheet.extend(shared + group)
        layers.append((_uri("image/svg+xml", ET.tostring(sheet)), drift))
    return layers


def _jpeg_size(raw, name):
    at = 2
    while at + 9 < len(raw) and raw[at] == 0xFF:
        marker = raw[at + 1]
        if marker == 0xFF:
            at += 1
            continue
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", raw[at + 5:at + 9])
            return width, height
        at += 2 + struct.unpack(">H", raw[at + 2:at + 4])[0]
    raise PictureError(f"{name}: not a readable JPEG")


def _webp_size(raw, name):
    form = raw[12:16]
    if form == b"VP8X" and len(raw) >= 30:
        return tuple(1 + int.from_bytes(raw[at:at + 3], "little") for at in (24, 27))
    if form == b"VP8 " and len(raw) >= 30:
        return tuple(v & 0x3FFF for v in struct.unpack("<HH", raw[26:30]))
    if form == b"VP8L" and len(raw) >= 25:
        bits = int.from_bytes(raw[21:25], "little")
        return 1 + (bits & 0x3FFF), 1 + (bits >> 14 & 0x3FFF)
    raise PictureError(f"{name}: not a readable WebP")


def kind(raw):
    """The picture's real type, whatever its name says."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) > 24:
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return "webp"
    if b"<svg" in raw[:2000]:
        return "svg"
    return None


def measure(raw, name):
    """(mime type, width, height)"""
    found = kind(raw)
    require(found, f"{name}: use an SVG, PNG, JPEG or WebP file")
    if found == "png":
        mime, (width, height) = "image/png", struct.unpack(">II", raw[16:24])
    elif found == "jpg":
        mime, (width, height) = "image/jpeg", _jpeg_size(raw, name)
    elif found == "webp":
        mime, (width, height) = "image/webp", _webp_size(raw, name)
    else:
        mime, (width, height) = "image/svg+xml", _svg_size(raw, name)
    require(width > 0 and height > 0, f"{name}: the picture has no size")
    return mime, width, height


def _picture(row, base, where):
    require(isinstance(row, dict) and text(row.get("file")), f"{where}: file is required")
    require(text(row.get("alt")), f"{where}: alt is required; say what the picture shows")
    focus = row.get("focus", "50% 50%")
    require(isinstance(focus, str) and FOCUS.fullmatch(focus), f'{where}: focus must look like "50% 70%"')
    path = Path(base) / row["file"]
    require(path.is_file(), f"{where}: {row['file']} not found")
    size = path.stat().st_size
    require(size <= LIMIT, f"{where}: {row['file']} is {size / 1e6:.1f} MB; shrink it below {LIMIT / 1e6:.0f} MB")
    raw = path.read_bytes()
    mime, width, height = measure(raw, row["file"])
    layers = _layers(raw, row["file"]) if mime == "image/svg+xml" else []
    return Picture(_uri(mime, raw), width, height, row["alt"], focus, layers)


def load(path):
    path = Path(path)
    return build(read_json(path), path.parent)


def build(data, base=Path(".")):
    require(isinstance(data, dict) and data.get("schema") == SCHEMA, f"expected schema {SCHEMA}")
    unknown = sorted(set(data) - KEYS)
    require(not unknown, f"unknown key: {', '.join(unknown)}")
    require(text(data.get("made_with")), "made_with is required; name the tool or person that made the pictures")
    for key in ("idea", "style"):
        require(key not in data or text(data[key]), f"{key} must be text")
    require("colour" not in data or (isinstance(data["colour"], str) and COLOUR.fullmatch(data["colour"])), 'colour must look like "#c32c1c"')
    ref = data.get("reference")
    if ref is not None:
        require(isinstance(ref, dict) and text(ref.get("title")), "reference needs a title")
        for key in ("creator", "licence", "borrowed", "url"):
            require(key not in ref or text(ref[key]), f"reference {key} must be text")
        problem = check_url(ref["url"], https_only=True) if "url" in ref else None
        require(not problem, f"reference: {problem}")
    cover = _picture(data["cover"], base, "cover") if "cover" in data else None
    rows, sections = data.get("sections", []), {}
    require(isinstance(rows, list), "sections must be a list")
    for row in rows:
        require(isinstance(row, dict) and text(row.get("section")), "every section picture names its section heading")
        require(row["section"] not in sections, f"{row['section']}: one picture per section")
        sections[row["section"]] = _picture(row, base, row["section"])
    require(cover or sections, "add a cover, a section picture or both")
    return Pictures(data, cover, sections)


def _img(p):
    crop = "" if p.focus == "50% 50%" else f' style="object-position:{p.focus}"'
    if not p.layers:
        return _sheet(f'<img src="{p.uri}" width="{p.width}" height="{p.height}" alt="{escape(p.alt, quote=True)}"{crop}>')
    out = ""
    for uri, drift in p.layers:
        across, down = drift.split() if drift else ("", "")
        style = "".join((f"object-position:{p.focus};" if crop else "", f"--drift:{across}% {down}%" if drift else ""))
        out += (f'<img{" class=drift" if drift else ""} src="{uri}" width="{p.width}" height="{p.height}" '
                f'alt="{"" if out else escape(p.alt, quote=True)}"' + (f' style="{style}">' if style else ">"))
    return _sheet(out)


def _sheet(images):
    return f'<div class="sheet"><div class="ink">{images}</div></div>'


def _luminance(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def body_attributes(pics):
    """The page takes the pictures' colour for its accents too, where text in it stays readable."""
    colour = pics.data.get("colour") if pics else None
    names = ["covered"] if pics and pics.cover else []
    if colour:
        names.append("tinted")
        if (PAPER + 0.05) / (_luminance(colour) + 0.05) >= 4.5:
            names.append("toned")
    return (f' class="{" ".join(names)}"' if names else "") + (f' style="--tint:{colour}"' if colour else "")


def cover_html(pics):
    if not pics or not pics.cover:
        return ""
    return f'<figure class="cover">{_img(pics.cover)}<figcaption>Illustration: {escape(pics.data["made_with"])}</figcaption></figure>'


def section_html(pics, heading):
    found = pics.sections.get(heading) if pics else None
    return f'<figure class="scene">{_img(found)}</figure>' if found else ""


def credit_html(pics):
    if not pics:
        return ""
    several = len(pics.sections) + bool(pics.cover) > 1
    said = (f"The pictures are illustrations made with {pics.data['made_with']}. They show the subject and hold no data."
            if several else f"The picture is an illustration made with {pics.data['made_with']}. It shows the subject and holds no data.")
    out, ref = escape(said), pics.data.get("reference")
    if ref:
        title = f"<i>{escape(ref['title'])}</i>"
        if "url" in ref:
            title = f'<a href="{escape(ref["url"], quote=True)}">{title}</a>'
        out += (" Its look" if not several else " Their look") + " borrows " + (escape(ref["borrowed"]) + " from " if "borrowed" in ref else "from ") + title
        out += f" by {escape(ref['creator'])}" if "creator" in ref else ""
        out += f" ({escape(ref['licence'])})" if "licence" in ref else ""
        out += "."
    return f'<p class="credit">{out}</p>'


# Generating a picture with an assistant that is already signed in on this computer.

TOOLS = {"codex": "codex", "antigravity": "agy"}
ASK = ("Use your built-in image generation tool to make exactly one picture and save it in the current folder as "
       "picture.png. Do not draw it with code, do not make variants and do not write any other file. "
       "No words, letters, numbers, logos or signatures in the picture.\n\n")
LIGHTS = ("daylight", "backlit")
ENGRAVER = Path(__file__).resolve().parents[2] / "templates" / "engrave.js"
KEY = re.compile(r"(_API_KEY|_ACCESS_TOKEN|_AUTH_TOKEN)$")


def available():
    return [name for name, binary in TOOLS.items() if shutil.which(binary)]


def command(tool, prompt):
    binary = shutil.which(TOOLS[tool])
    if not binary:
        raise PictureError(f"{TOOLS[tool]} is not installed. Draw the picture as an SVG, or give the user the prompt")
    if tool == "codex":  # the user's own Codex settings may allow the whole disk, so leave them out
        return [binary, "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "-s", "workspace-write", prompt]
    return [binary, "-p", prompt, "--no-server", "--sandbox", "--mode", "accept-edits",
            "--print-timeout", "300s", "--output-format", "stream-json"]


def _newest(folder):
    """The latest real picture in a folder. A tool's own report of success is no proof that there is one."""
    found = []
    for path in Path(folder).rglob("*") if Path(folder).is_dir() else ():
        if path.suffix.lower() in (".png", ".jpg", ".jpeg") and path.is_file() and not path.is_symlink():
            with path.open("rb") as handle:
                if kind(handle.read(64)) in ("png", "jpg"):
                    found.append(path)
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def _shrink(source, target):
    """Save a smaller JPEG with whatever this computer has. False if it has nothing suitable."""
    width, height = measure(source.read_bytes(), source.name)[1:]
    smaller = ["-Z", str(WIDE)] if max(width, height) > WIDE else []  # sips would also enlarge
    size = f"{WIDE}x{WIDE}>"
    for binary, args in (("sips", ["-s", "format", "jpeg", "-s", "formatOptions", "82", *smaller, str(source), "--out", str(target)]),
                         ("magick", [str(source), "-resize", size, "-quality", "82", str(target)]),
                         ("convert", [str(source), "-resize", size, "-quality", "82", str(target)])):
        found = shutil.which(binary)
        if found and subprocess.run([found, *args], capture_output=True, timeout=60).returncode == 0 and target.is_file():
            return True
    return False


def make(tool, prompt, out, timeout=420):
    """Have one picture generated and return its path. API keys are withheld, so the user's sign-in is used."""
    out = Path(out)
    require(out.parent.is_dir(), f"{out.parent} is not a folder")
    env = {k: v for k, v in os.environ.items() if not KEY.search(k)}
    with tempfile.TemporaryDirectory(prefix="ar-picture-") as work:
        try:
            done = subprocess.run(command(tool, ASK + prompt), cwd=work, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            raise PictureError(f"{tool} took longer than {timeout} seconds") from None
        found = _newest(work)
        if not found and tool == "antigravity":  # it keeps the picture in its own folder for the conversation
            run = re.search(r'"conversation_id"\s*:\s*"([A-Za-z0-9-]+)"', done.stdout)
            found = _newest(Path.home() / ".gemini" / "antigravity-cli" / "brain" / run.group(1)) if run else None
        if not found:
            said = (done.stderr.strip() or done.stdout.strip())[-400:]
            raise PictureError(f"{tool} made no picture (exit {done.returncode}). It said: {said or 'nothing'}")
        if found.stat().st_size > HEAVY and _shrink(found, out.with_suffix(".jpg")):
            return out.with_suffix(".jpg")
        target = out.with_suffix("." + kind(found.read_bytes()[:64]))
        shutil.copyfile(found, target)
        return target


PLATE = """<!doctype html><meta charset="utf-8"><script>
%s
</script><body><img id="drawing" src="%s"><pre id="plate"></pre><script>
onload = () => { document.getElementById('plate').textContent = engrave(document.getElementById('drawing'), %s) }
</script>"""


def engrave(drawing, out, lights=("daylight",), seed=8, paper=True):
    """Render a drawing as a hand-tinted engraving in the local Chrome, one JPEG for each light."""
    drawing, out = Path(drawing), Path(out)
    require(drawing.is_file(), f"{drawing} not found")
    require(out.parent.is_dir(), f"{out.parent} is not a folder")
    raw = drawing.read_bytes()
    mime, width, height = measure(raw, drawing.name)
    require(0.2 <= width / height <= 5, f"{drawing.name}: the drawing is too long and thin for a plate")
    wide, margin = 1200, 64 if paper else 0
    source = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    options = {"margin": margin, "seed": seed, "width": wide, "height": round((wide - 2 * margin) * height / width) + 2 * margin}
    binary, script, saved = layout.chrome(), ENGRAVER.read_text(encoding="utf-8"), []
    work = Path(tempfile.mkdtemp(prefix="ar-engrave-"))
    try:
        for light in lights:
            page = work / "plate.html"
            page.write_text(PLATE % (script, source, json.dumps({**options, "lit": light == "backlit"})), encoding="utf-8")
            done = layout._run(binary, work, "--virtual-time-budget=30000", "--dump-dom", page.as_uri())
            found = re.search(r'<pre id="plate">data:image/jpeg;base64,([A-Za-z0-9+/=]+)</pre>', done.stdout)
            require(found, f"Chrome could not engrave {drawing.name}")
            target = out.with_name(f"{out.stem}-{light}.jpg") if len(lights) > 1 else out.with_suffix(".jpg")
            target.write_bytes(base64.b64decode(found.group(1)))
            saved.append(target)
    finally:
        shutil.rmtree(work, ignore_errors=True)  # Chrome may still be closing its profile
    return saved


def cmd_picture(a):
    if a.engrave:
        require(a.prompt and a.output, "give a drawing and an output path")
        for path in engrave(a.prompt, a.output, LIGHTS if a.engrave == "both" else (a.engrave,), paper=not a.no_paper):
            print(path)
        return
    require(not a.no_paper, "--no-paper goes with --engrave")
    if not a.tool:
        print(json.dumps({"available": available()}))
        return
    require(a.prompt and a.output, "give a prompt file and an output path")
    prompt = a.prompt.read_text(encoding="utf-8").strip()
    require(prompt, "the prompt file is empty")
    saved = make(a.tool, prompt, a.output)
    if saved.stat().st_size > HEAVY:
        print(f"review: {saved.name} is {saved.stat().st_size / 1e6:.1f} MB; shrink it before you send the report", file=sys.stderr)
    print(saved)


def register(sub):
    p = sub.add_parser("picture", help="engrave a drawing, or have Codex or Antigravity generate one picture; with no option, list which of the two are installed")
    p.add_argument("prompt", type=Path, nargs="?", help="text file with the picture brief, or the drawing to engrave (SVG, PNG or JPEG)")
    p.add_argument("output", type=Path, nargs="?", help="where to save it; the ending follows the real file type")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--with", dest="tool", choices=TOOLS, help="generate with your own sign-in")
    how.add_argument("--engrave", choices=(*LIGHTS, "both"), help="turn a drawing into a hand-tinted engraving (needs Chrome)")
    p.add_argument("--no-paper", action="store_true", help="with --engrave, leave out the paper border; use this for pictures inside a report")
    p.set_defaults(fn=cmd_picture)

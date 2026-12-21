"""Prepare an app handoff. No page interaction."""

import json
import shlex
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from . import browser, routes

EXPORTS = {
    "gemini": ("google", "Export to Docs, then File → Download → Markdown. Plain text drops links."),
    "chatgpt": ("openai", "Copy or download the report and confirm links survived."),
    "perplexity": ("perplexity", "Export as Markdown."),
    "claude": ("anthropic", "Copy or download as Markdown."),
}


def clipboard(prompt):
    for tool in ("pbcopy", "wl-copy", "xclip"):
        if shutil.which(tool):
            args = [tool] + (["-selection", "clipboard"] if tool == "xclip" else [])
            return subprocess.run(args, input=prompt.encode(), check=False).returncode == 0
    return False


def prepare(a):
    prompt = a.prompt.read_text(encoding="utf8")
    if not prompt.strip():
        raise ValueError("empty prompt")
    base = routes.APPS[a.app][1]
    if a.app == "perplexity":
        base += "search"
    candidate = base + "?" + urlencode({"q": prompt})
    prefill = a.app != "gemini" and len(candidate) <= 6000
    url = candidate if prefill else base
    now = datetime.now(timezone.utc)
    out = a.out or Path(now.strftime("research-%Y%m%d-%H%M%S-%f"))
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = out / "prompt.txt"
    if (out / "app.json").exists():
        raise ValueError("choose a fresh output directory")
    with path.open("x", encoding="utf8") as f:
        f.write(prompt)
    with (out / "app.json").open("x", encoding="utf8") as f:
        json.dump(dict(app=a.app, time=now.isoformat(), url=url), f, indent=2)
    print(f"Prompt saved to {path}")
    if a.print_only:
        print(f"Open {base} and paste the prompt manually. Browser and clipboard unchanged.")
    else:
        # A provider may treat a query URL as immediate submission. Keep it local.
        print(
            "Paste the copied prompt."
            if clipboard(prompt)
            else "Clipboard unavailable. Paste from prompt.txt."
        )
        if a.profile:
            browser.start(a.profile, base)
        else:
            opener = shutil.which("open") or shutil.which("xdg-open")
            if not opener or subprocess.run([opener, base]).returncode:
                print(f"Open {base} manually and paste the prompt.")
    provider, steps = EXPORTS[a.app]
    print("Check the prompt, enable Deep Research, press Send, wait and export with links.")
    print(steps, "UI labels unconfirmed: check on first use.")
    print(
        shlex.join(
            [
                "ar",
                "run",
                "import",
                "EXPORT.md",
                "--vault",
                ".",
                "--provider",
                provider,
                "--surface",
                a.app + "-app",
                "--prompt",
                str(path),
            ]
        )
    )


def register(ops):
    p = ops.add_parser("open", help="prepare a user-submitted research prompt")
    p.add_argument("--app", choices=routes.APPS, required=True)
    p.add_argument("--prompt", type=Path, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--print-only", action="store_true", help="write files without opening or copying")
    p.add_argument("--profile")
    p.set_defaults(fn=prepare)

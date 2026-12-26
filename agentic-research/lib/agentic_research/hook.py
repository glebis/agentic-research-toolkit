"""Claude Code Stop hook: check evidence files changed in this conversation before Claude finishes.

It runs in every conversation while the plugin is installed, so it stays silent and does
almost nothing until the conversation names an evidence file.

Clear errors send Claude back to fix them, a limited number of times. Anything else, and
anything still open after that, is shown to the user. The hook runs without a person
choosing the files, so it opens nothing outside the project folder.

A pass means the recorded values are printed on the saved pages, not that they are true.
"""
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from . import ledger, pagecheck, settings, shortlist

NAMES = {"evidence.json", "shortlist.json"}
SKIP = {"node_modules", "__pycache__", "venv", "dist", "build"}
WALK_SECONDS = 5
SHOWN = 8


def started(transcript):
    """When the conversation began, so files left over from earlier work stay out."""
    try:
        with open(transcript, encoding="utf-8") as lines:
            for line in lines:
                stamp = json.loads(line).get("timestamp")
                if stamp:
                    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except (OSError, TypeError, ValueError, AttributeError):
        pass
    return time.time() - 86400


def mentioned(transcript):
    """Whether the conversation or its subagents named an evidence file. Unreadable counts as yes."""
    try:
        path = Path(transcript)
        for log in [path, *path.with_suffix("").rglob("*.jsonl")]:
            with open(log, "rb") as lines:
                if any(name.encode() in line for line in lines for name in NAMES):
                    return True
        return False
    except (OSError, TypeError):
        return True


def find(root):
    """Return (evidence files, whether the whole folder was searched)."""
    found, deadline = [], time.monotonic() + WALK_SECONDS
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP]
        found += [Path(folder) / name for name in files if name in NAMES]
        if time.monotonic() > deadline:
            return found, False
    return found, True


def ours(path, root):
    """Whether the file looks like this toolkit's, even when it is broken: the names are common ones."""
    if not pagecheck.within(root, path):
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return True  # surfaces as an error below
    if path.name == "shortlist.json":
        return shortlist.SCHEMA in text
    return '"schema_version"' in text and '"claims"' in text and '"sources"' in text


def ledger_of(path, root):
    """The ledger file a shortlist points to, or None when embedded, outside the root or unreadable."""
    try:
        raw = shortlist.read_json(path).get("ledger")
        if isinstance(raw, str) and pagecheck.within(root, path.parent / raw):
            return (path.parent / raw).resolve()
    except (OSError, ValueError, AttributeError):
        pass
    return None


def changed(paths, since):
    try:
        return any(p.stat().st_mtime >= since for p in paths if p)
    except OSError:
        return True  # a broken link should surface as an error, not vanish


def inspect(root, since):
    """Return (errors, warnings) for evidence files changed since `since`."""
    errors, warnings = [], []
    files, complete = find(root)
    if not complete:
        warnings.append("the project is large, so only part of it was searched for evidence files")
    for path in sorted(files):
        book_path = ledger_of(path, root) if path.name == "shortlist.json" else None
        if not changed((path, book_path), since) or not ours(path, root):
            continue
        label = path.relative_to(root)
        try:
            data = shortlist.read_json(path)
            if path.name == "shortlist.json":
                if isinstance(data, dict) and isinstance(data.get("ledger"), str) and book_path is None:
                    warnings.append(f"{label}: its evidence file is outside the project, so it was not checked")
                    continue
                sl = shortlist.load(path)
                lines, book = sl.warnings, sl.ledger
                base = book_path.parent if book_path else path.parent
            else:
                lines, book, base = ledger.validate(data), data, path.parent
            # A ledger called evidence.json is looked up once, on its own turn.
            if book_path is None or book_path.name != "evidence.json":
                checked, problems = pagecheck.check(book, base, root=root)
                total = sum(len(c["evidence"]) for c in book["claims"])
                missing = [p for p in problems if "no saved page for: " in p]
                lines = lines + [p for p in problems if p not in missing]
                if checked < total:
                    where = "".join("; no saved page for: " + p.split("no saved page for: ")[1] for p in missing)
                    warnings.append(f"{label}: {checked} of {total} evidence values looked up on saved pages{where}")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f"{label}: {exc}")
            continue
        for line in lines:
            if isinstance(line, ledger.Wrong):
                errors.append(f"{label}: {line}")
            elif not isinstance(line, ledger.Reminder):
                warnings.append(f"{label}: {line}")
    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))


def state_file(session):
    return Path.home() / ".agentic-research" / "state" / (re.sub(r"[^\w-]", "-", str(session))[:80] + ".json")


def recall(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"rounds": int(data["rounds"]), "seen": list(data["seen"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"rounds": 0, "seen": []}


def remember(path, state):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
        for old in path.parent.glob("*.json"):
            if old.stat().st_mtime < time.time() - 30 * 86400:
                old.unlink()
        return True
    except OSError:
        return False


def listed(lines):
    more = [f"- and {len(lines) - SHOWN} more"] if len(lines) > SHOWN else []
    return "\n".join([f"- {line}" for line in lines[:SHOWN]] + more)


def respond(event, root):
    """The hook's JSON answer, or None to stay silent."""
    config, notes = settings.load(root)
    mode, limit = config["check.on_finish"][0], config["check.fix_rounds"][0]
    if mode == "off" or not mentioned(event.get("transcript_path")):
        return None
    errors, warnings = inspect(root, started(event.get("transcript_path")))
    warnings += [f"settings: {n}" for n in notes] if errors or warnings else []
    path = state_file(event.get("session_id"))
    state = recall(path)
    # Forget what was fixed, so the same error counts again if it comes back.
    state["seen"] = [line for line in state["seen"] if line in errors or line in warnings]
    again = bool(event.get("stop_hook_active"))
    rounds = state["rounds"] if again else 0
    # A new request starts a new count, but errors Claude already left open don't stop it twice.
    fresh = [e for e in errors if e not in state["seen"]]
    if mode == "stop" and errors and rounds < limit and (fresh or rounds):
        if remember(path, {"rounds": rounds + 1, "seen": state["seen"] + fresh}):
            return {"decision": "block", "reason":
                    "The evidence files have errors:\n" + listed(errors)
                    + "\nCompare each one with its source and correct the record and anything you wrote from it. "
                    "If the source doesn't settle it, mark the claim unverified, say why in its `note`, and tell the user. "
                    "Don't delete a claim or its saved page to clear the message."}
    lines = errors + warnings
    new = [line for line in lines if line not in state["seen"]]
    if lines or path.exists():
        remember(path, {"rounds": rounds, "seen": state["seen"] + new})
    if not new and not (again and errors):
        return None
    head = f"Evidence check: {len(errors)} problem{'s' * (len(errors) != 1)} still open" if errors else "Evidence check"
    return {"systemMessage": f"{head}\n{listed(lines)}"}


def run(a):
    try:
        event = json.load(sys.stdin)
        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".").resolve()
        answer = respond(event, root)
    except Exception as exc:  # a broken check must not trap the conversation, nor look like a pass
        answer = {"systemMessage": f"Evidence check could not run: {exc}"}
    if answer:
        print(json.dumps(answer, ensure_ascii=False))


def register(sub):
    sub.add_parser("hook", help="used by Claude Code when it finishes; reads the event on stdin").set_defaults(fn=run)

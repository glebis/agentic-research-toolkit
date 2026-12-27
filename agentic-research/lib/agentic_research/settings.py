"""Settings for the plugin, with defaults that work without any file.

Two optional JSON files hold only what someone changed, as {"name": value}:
  ~/.agentic-research/settings.json   one person, every project
  .agentic-research.json              one project, found in this folder or a parent; it wins

To add a setting, declare it in SETTINGS. `ar config` and the skill's setup read
the declaration, so nothing else needs to change.
"""
import json
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_FILE = ".agentic-research.json"


@dataclass(frozen=True)
class Setting:
    default: object
    help: str
    choices: dict = None  # value -> what it does
    low: int = None
    high: int = None
    ask: bool = False  # setup asks about it; the rest keep their defaults quietly

    def parse(self, raw):
        """A value from a file or the command line, or ValueError."""
        if isinstance(self.default, bool):
            value = {"true": True, "on": True, "yes": True, "false": False, "off": False, "no": False}.get(
                str(raw).lower())
            if value is None:
                raise ValueError("use true or false")
            return value
        if isinstance(self.default, int):
            try:
                value = int(str(raw))
            except ValueError:
                raise ValueError("use a whole number") from None
            if (self.low is not None and value < self.low) or (self.high is not None and value > self.high):
                raise ValueError(f"use a number from {self.low} to {self.high}")
            return value
        if not isinstance(raw, str) or self.choices and raw not in self.choices:
            raise ValueError(f"use {', '.join(self.choices)}" if self.choices else "use text")
        return raw


SETTINGS = {
    "check.on_finish": Setting(
        "stop", "What happens when Claude finishes and its evidence files have problems.",
        choices={"stop": "Claude has to fix clear errors first; everything else is shown to you as a warning",
                 "warn": "Claude finishes and you see the problems",
                 "off": "nothing is checked"}, ask=True),
    "check.fix_rounds": Setting(
        1, "How many times Claude is sent back to fix clear errors before you are told what is still open.",
        low=1, high=5),
    "report.preset": Setting(
        "auto", "How a finished report looks when you don't name a style.",
        choices={"auto": "Claude picks what fits the research and the reader",
                 "swiss": "large type with the answer first",
                 "tufte": "text with charts, and sources in the margin",
                 "staged": "a page laid out for its subject, with full-screen pictures, large quotations and things to count",
                 "summary": "one page for the person who has to approve it, then the evidence",
                 "catalogue": "cards and a table to browse and filter"}, ask=True),
    "report.pictures": Setting(
        "off", "Who makes a cover and illustrations for a report.",
        choices={"off": "no pictures unless you ask for them",
                 "claude": "Claude draws them",
                 "codex": "Codex makes them with your own sign-in",
                 "antigravity": "Antigravity makes them with your own sign-in"}, ask=True),
    "report.layout_check": Setting(
        "errors", "What happens when the layout check of a finished page finds faults.",
        choices={"errors": "Claude has to fix the faults",
                 "warn": "faults are listed, and the page can go out",
                 "off": "Claude skips the check"}),
    "report.critique": Setting(
        True, "Claude looks at the finished page and improves it once before you get it."),
}


def user_file():
    return Path.home() / ".agentic-research" / "settings.json"


def project_file(start="."):
    start = Path(start).resolve()
    return next((p / PROJECT_FILE for p in (start, *start.parents) if (p / PROJECT_FILE).is_file()), None)


def read(path):
    if path is None or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def load(start="."):
    """Return ({name: (value, where)}, problems). A bad entry falls back and is reported."""
    values, problems = {name: (s.default, "default") for name, s in SETTINGS.items()}, []
    for path in (user_file(), project_file(start)):
        try:
            found = read(path)
        except (OSError, ValueError) as exc:
            problems.append(str(exc))
            continue
        for name, raw in found.items():
            if name not in SETTINGS:
                problems.append(f"{path}: unknown setting {name}")
                continue
            try:
                values[name] = (SETTINGS[name].parse(raw), str(path))
            except ValueError as exc:
                problems.append(f"{path}: {name}: {exc}")
    return values, problems


def get(name, start="."):
    return load(start)[0][name][0]


def save(name, raw, path):
    """Write one setting, or remove it when `raw` is None. Other entries stay as they are."""
    if name not in SETTINGS:
        raise ValueError(f"unknown setting {name}; choose from {', '.join(SETTINGS)}")
    data = read(path)
    if raw is None:
        data.pop(name, None)
    else:
        data[name] = SETTINGS[name].parse(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def register(sub):
    p = sub.add_parser("config", help="show or change settings")
    p.set_defaults(fn=show, json=False)
    p.add_argument("--json", action="store_true", help="names, values, defaults and choices, for setup")
    ops = p.add_subparsers(dest="config_cmd")
    for op in ("set", "unset"):
        c = ops.add_parser(op)
        c.add_argument("name")
        if op == "set":
            c.add_argument("value")
        c.add_argument("--project", action="store_true", help="only for this project, in " + PROJECT_FILE)
        c.set_defaults(fn=change)


def show(a):
    values, problems = load()
    if a.json:
        print(json.dumps([{"name": n, "value": values[n][0], "from": values[n][1], "default": s.default,
                           "help": s.help, "choices": s.choices, "ask": s.ask} for n, s in SETTINGS.items()],
                         ensure_ascii=False, indent=2))
    else:
        for name, setting in SETTINGS.items():
            value, where = values[name]
            print(f"{name} = {json.dumps(value)}  ({where})\n    {setting.help}")
            for choice, does in (setting.choices or {}).items():
                print(f"    {choice}: {does}")
    for line in problems:
        print(f"review: {line}", file=sys.stderr)


def change(a):
    path = (project_file() or Path(PROJECT_FILE).resolve()) if a.project else user_file()
    save(a.name, getattr(a, "value", None), path)
    value, where = load()[0][a.name]
    print(f"{a.name} = {json.dumps(value)}  ({where})")

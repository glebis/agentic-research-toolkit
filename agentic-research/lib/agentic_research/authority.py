"""ar authority: classify ledger sources as owner | independent | aggregator | community | unknown.

A registry maps domains to an authority; subdomains match their parent
(sub.example.com -> example.com). `owners` are domains that own the facts
being checked. Only the host is considered, never the path.
"""
import json
from pathlib import Path

from . import ledger
from .urls import host

DEFAULTS = {
    **{d: "community" for d in ("reddit.com", "news.ycombinator.com", "stackoverflow.com", "stackexchange.com",
                                 "x.com", "twitter.com", "discord.com")},
    **{d: "aggregator" for d in ("g2.com", "capterra.com", "alternativeto.net", "producthunt.com",
                                  "idealo.de", "geizhals.de", "pricespy.co.uk")},
}


def suffix_match(name, domains):
    """Longest registered domain that equals name or is a parent of it."""
    best = None
    for d in domains:
        d = d.lower().lstrip(".")
        if (name == d or name.endswith("." + d)) and (best is None or len(d) > len(best)):
            best = d
    return best


def classify(url, registry=None, owners=()):
    name = host(url).lower()
    if not name:
        return "unknown"
    if suffix_match(name, owners):
        return "owner"
    table = {**DEFAULTS, **{k.lower(): v for k, v in (registry or {}).items()}}
    hit = suffix_match(name, table)
    return table[hit] if hit else "unknown"


def cmd_authority(a):
    path = Path(a.ledger)
    data = json.loads(path.read_text(encoding="utf-8"))
    ledger.validate(data)  # never classify or write back a ledger that fails validation
    registry = json.loads(Path(a.registry).read_text(encoding="utf-8")) if a.registry else None
    if registry is not None and not isinstance(registry, dict):
        raise ValueError("registry must be a JSON object of domain: authority")
    bad = [v for v in (registry or {}).values() if v not in ledger.AUTHORITY]
    if bad:
        raise ValueError(f"registry has invalid authority values: {sorted(set(map(str, bad)))}")
    changed = 0
    for s in data.get("sources", []):
        if "authority" in s:
            continue
        s_auth = classify(s.get("url", ""), registry, a.owner or ())
        print(f"{s.get('id')}\t{s_auth}\t{host(s.get('url', ''))}")
        if a.write:
            s["authority"] = s_auth
            changed += 1
    if a.write:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote authority for {changed} sources")


def register(sub):
    p = sub.add_parser("authority", help="classify ledger sources by authority")
    p.add_argument("ledger", type=Path)
    p.add_argument("--registry", type=Path, help="JSON {domain: authority}")
    p.add_argument("--owner", action="append", help="domain that owns the facts (repeatable)")
    p.add_argument("--write", action="store_true", help="fill in missing authority in place")
    p.set_defaults(fn=cmd_authority)

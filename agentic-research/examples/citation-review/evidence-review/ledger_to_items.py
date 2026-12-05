#!/usr/bin/env python3
"""Project a reviewed evidence ledger into research-catalogue items."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def project(ledger, editorial):
    sources = {row["id"]: row for row in ledger["sources"]}
    claims = {row["id"]: row for row in ledger["claims"]}
    order = editorial.get("order", list(claims))
    copy = editorial.get("copy", {})
    if len(claims) != len(ledger["claims"]) or len(order) != len(claims) or set(order) != claims.keys() or copy.keys() - claims.keys():
        raise ValueError("Editorial order must include each claim once; copy must reference existing IDs.")
    ids = {key: re.sub(r"[^a-z0-9_]+", "_", key.lower()) for key in claims}
    if len(set(ids.values())) != len(ids):
        raise ValueError("Catalogue ID collision.")
    rows = []
    for rank, key in enumerate(order):
        claim = claims[key]
        evidence = claim["evidence"]
        refs = {row["source_id"]: sources[row["source_id"]] for row in evidence}
        # Only links with retained, reviewed evidence appear as citations.
        def linkable(url):
            return urlsplit(url).scheme == "https" and not re.search(r"[\s)]", url)
        links = [s["url"] for s in refs.values() if linkable(s["url"])]
        rendered = [f"[{sid}]({s['url']})" for sid, s in refs.items() if linkable(s["url"])]
        locators = " · ".join(
            f"{e['source_id']} ({refs[e['source_id']]['checked_on']}; {refs[e['source_id']]['route']})"
            f"{' ' + e['position'] if e.get('position') else ''}: {e['locator']} → {e.get('excerpt') or e['value']}"
            for e in evidence
        )
        note = copy.get(key, {}).get("note") or claim.get("note")
        rows.append({
            "id": ids[key], "claimId": key, "order": rank,
            "name": claim["statement"], "short": copy.get(key, {}).get("short", claim["statement"]),
            "status": claim["status"], "checked": max((s["checked_on"] for s in refs.values()), default=None),
            "note": note or "See the evidence in the detail view.",
            "url": links[0] if links else None, "sources": " · ".join(rendered),
            "locators": locators or "No supporting evidence was verified for this claim.",
        })
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("editorial", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    args.output.write_text(json.dumps(project(read(args.ledger), read(args.editorial)), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

"""Read last30days agent JSON, never treat snippets as evidence."""

import json
import sys
from datetime import date
from pathlib import Path

from . import ledger, public
from .urls import check_url


def import_posts(a):
    data = json.loads(a.file.read_text(encoding="utf8"))
    if (
        not isinstance(data, dict)
        or data.get("schema_version") != "1.4"
        or not isinstance(data.get("results"), list)
    ):
        raise ValueError("expected last30days --emit=json --json-profile=agent version 1.4")
    sources, claims = [], []
    for i, row in enumerate(data["results"], 1):
        if not isinstance(row, dict) or not isinstance(row.get("url"), str) or check_url(row["url"]):
            continue
        sid = f"post-{i}"
        sources.append(
            dict(
                id=sid,
                url=row["url"],
                published_at=row.get("published_at"),
                checked_on=date.today().isoformat(),
                route="imported",
                status="missing",
                role="lead",
            )
        )
        claims.append(
            dict(
                id=f"claim-{i}",
                statement=row.get("title") or row.get("summary") or row["url"],
                status="unverified",
                evidence=[],
                lead_id=sid,
                note=f"Unread last30days lead {sid}. Check the original and date.",
            )
        )
    skipped = len(data["results"]) - len(sources)
    if skipped:
        print(f"Skipped {skipped} entries without usable URLs.", file=sys.stderr)
    if not sources:
        raise ValueError("no usable posts to import")
    result = dict(
        schema_version=1, decision_claim_ids=[], question=data.get("query"), sources=sources, claims=claims
    )
    ledger.validate(result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def register(sub):
    ops = sub.add_parser("firsthand", help="import unread community leads").add_subparsers(required=True)
    public.register_github(ops)
    p = ops.add_parser("import")
    p.add_argument("file", type=Path)
    p.add_argument("--tool", choices=["last30days"], required=True)
    p.set_defaults(fn=import_posts)

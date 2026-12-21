"""Scholarly leads and field-by-field DOI reconciliation."""

import hashlib
import json
import os
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote, unquote, urlencode

from . import public, transport

OA = "https://api.openalex.org/works"
CR = "https://api.crossref.org/works/"


def openalex(row):
    if not isinstance(row, dict) or not row.get("id"):
        raise ValueError("missing OpenAlex work ID")
    return dict(
        title=row.get("title"),
        doi=row.get("doi"),
        year=row.get("publication_year"),
        venue=((row.get("primary_location") or {}).get("source") or {}).get("display_name"),
        authors=[(a.get("author") or {}).get("display_name") for a in row.get("authorships", [])[:3]],
        cited_by_count=row.get("cited_by_count"),
        openalex_id=row["id"],
        role="lead",
    )


def crossref(row):
    if not isinstance(row, dict) or not (row.get("DOI") or row.get("title")):
        raise ValueError("missing Crossref record")
    return dict(
        title=(row.get("title") or [None])[0],
        doi=row.get("DOI"),
        year=((row.get("published") or row.get("issued") or {}).get("date-parts") or [[None]])[0][0],
        venue=(row.get("container-title") or [None])[0],
        authors=[
            a.get("name") or f"{a.get('given','')} {a.get('family','')}".strip()
            for a in row.get("author", [])[:3]
        ],
        role="lead",
    )


def source(url, locator, record):
    ident = hashlib.sha256((url + locator).encode()).hexdigest()[:16]
    return dict(
        id="paper-" + ident,
        url=url,
        route="api",
        status="missing" if locator.startswith("results[") else "read",
        checked_on=date.today().isoformat(),
        locator=locator,
        record=record,
        role="lead",
    )


def bare_doi(value):
    text = value.strip()
    prefix = re.match(r"https?://(?:dx\.)?doi\.org/", text, re.I)
    if prefix:
        path = text[prefix.end():]
        if re.search(r"%(?![0-9a-fA-F]{2})", path):
            raise ValueError("invalid DOI URL encoding")
        return unquote(path, errors="strict")
    return re.sub(r"^doi:\s*", "", text, flags=re.I)


def doi_check(requested, record):
    value = record["doi"]
    if value is None or (isinstance(value, str) and not value.strip()):
        return "missing"
    if not isinstance(value, str):
        return "invalid"
    try:
        actual = bare_doi(value)
    except ValueError:
        return "invalid"
    return "match" if actual.lower() == requested.lower() else "mismatch"


def papers(a):
    if a.operation == "search":
        if not 1 <= a.rows <= 100:
            raise ValueError("rows must be 1–100")
        params = dict(search=a.query, **{"per-page": a.rows})
        if a.from_year is not None:
            if not 1000 <= a.from_year <= 9999:
                raise ValueError("expected a four-digit year")
            params["filter"] = f"from_publication_date:{a.from_year}-01-01"
        url = OA + "?" + urlencode(params)
        rows = transport.request(url).get("results")
        if not isinstance(rows, list):
            raise ValueError("missing OpenAlex results")
        result = [openalex(row) for row in rows]
        sources = [source(url, f"results[{i}].title", record) for i, record in enumerate(result)]
    else:
        doi = bare_doi(a.doi)
        if not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or ".." in doi.split("/"):
            raise ValueError("expected DOI 10.xxxx/...")
        path = quote(doi)
        oa, cr = OA + "/https://doi.org/" + path, CR + path
        contact = os.getenv("AR_CONTACT_EMAIL", "").strip()
        left = openalex(transport.request(oa))
        right = crossref(
            transport.request(cr + ("?" + urlencode({"mailto": contact}) if contact else "")).get("message")
        )
        checks = dict(openalex=doi_check(doi, left), crossref=doi_check(doi, right))
        differences = [k for k in ("title", "year", "venue", "authors") if left[k] != right[k]]
        if any(state != "match" for state in checks.values()):
            differences.insert(0, "doi")
        result = dict(
            requested_doi=doi,
            doi_checks=checks,
            openalex=left,
            crossref=right,
            disagreements=differences,
            next_step="Check the publisher's record. Neither index settles a conflict. Authors limited to the first three.",
        )
        sources = [source(oa, "title", left), source(cr, "message.title[0]", right)]
        for provider, item in zip(("openalex", "crossref"), sources):
            item["doi_check"] = checks[provider]
            if checks[provider] != "match":
                item["status"] = "missing"
    if a.ledger_sources:
        with a.ledger_sources.open("x", encoding="utf-8") as file:
            json.dump(sources, file, indent=2, ensure_ascii=False)
    print(json.dumps(result, indent=2, ensure_ascii=False))


def register(sub):
    ops = sub.add_parser("papers", help="find papers or compare DOI records").add_subparsers(
        dest="operation", required=True
    )
    public.register_papers(ops)
    search = ops.add_parser("search")
    search.add_argument("query")
    search.add_argument("--rows", type=int, default=10)
    search.add_argument("--from-year", type=int)
    doi = ops.add_parser("doi")
    doi.add_argument("doi")
    for p in (search, doi):
        p.add_argument("--ledger-sources", type=Path)
        p.set_defaults(fn=papers)

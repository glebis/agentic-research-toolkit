"""Public research endpoints. Keep original locators and distinguish leads from observations."""

import json
import re
from datetime import date, datetime
from urllib.parse import quote, urlencode, urlsplit

from . import transport
from .urls import check_url


def emit(provider, url, **data):
    print(
        json.dumps(
            dict(provider=provider, url=url, checked_on=date.today().isoformat(), **data),
            indent=2,
            ensure_ascii=False,
        )
    )


def rows(data, key):
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise ValueError(f"invalid or missing {key}")
    return items


def paper(a):
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", a.doi.strip(), flags=re.I)
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or set(doi.split("/")) & {".", ".."}:
        raise ValueError("expected DOI 10.xxxx/...")
    path = quote(doi)
    if a.operation == "retractions":
        url = "https://api.crossref.org/works/" + path
        record = transport.request(url).get("message")
        if not isinstance(record, dict) or str(record.get("DOI")).lower() != doi.lower():
            raise ValueError("Crossref returned a different or missing DOI")
        updates = rows(record, "updated-by") if "updated-by" in record else []
        retracted = any(str(item.get("type")).lower() == "retraction" for item in updates)
        status = "retraction-reported" if retracted else "other-update" if updates else "no-notice-found"
        emit(
            "crossref",
            url,
            doi=doi,
            status=status,
            updates=updates,
            locator="message.updated-by",
            note="Check the publisher notice. Absence of a notice does not establish validity.",
        )
        return
    base = "https://api.semanticscholar.org/"
    fields = "title,year,externalIds,url,authors,citationCount"
    related = a.operation == "related"
    if related:
        endpoint = "recommendations/v1/papers/forpaper/DOI:" + path
    else:
        endpoint = "graph/v1/paper/DOI:" + path + "/citations"
        fields += ",contexts,intents,isInfluential"
    url = base + endpoint + "?" + urlencode(dict(fields=fields, limit=a.rows))
    response = transport.request(url)
    items = rows(response, "recommendedPapers" if related else "data")
    emit(
        "semantic-scholar",
        url,
        doi=doi,
        results=[dict(r, role="lead") for r in items],
        partial=response.get("next") is not None,
        limit=a.rows,
    )


def register_papers(ops):
    for name in ("citations", "related", "retractions"):
        p = ops.add_parser(name)
        p.add_argument("doi")
        if name != "retractions":
            p.add_argument("--rows", type=limit, default=10)
        p.set_defaults(fn=paper)


def limit(value):
    if not 1 <= int(value) <= 100:
        raise ValueError("expected 1–100")
    return int(value)


def github(a):
    query = a.query.strip()
    if not query:
        raise ValueError("expected search terms")
    if a.repo:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repo):
            raise ValueError("expected OWNER/REPO")
        query += " repo:" + a.repo
    url = "https://api.github.com/search/issues?" + urlencode(
        dict(q=query + " is:issue is:public", per_page=a.rows)
    )
    response = transport.request(url)
    items = rows(response, "items")
    results = [
        dict(
            role="lead",
            url=r.get("html_url"),
            title=r.get("title"),
            created_at=r.get("created_at"),
            state=r.get("state"),
            comments=r.get("comments"),
        )
        for r in items
        if "pull_request" not in r
    ]
    emit(
        "github",
        url,
        results=results,
        partial=bool(response.get("incomplete_results") or response.get("total_count", 0) > len(items)),
        note="Read the issue and replies. A report alone does not establish prevalence.",
    )


def register_github(ops):
    p = ops.add_parser("search", help="find public GitHub issue reports")
    p.add_argument("query")
    p.add_argument("--source", choices=["github"], required=True)
    p.add_argument("--repo")
    p.add_argument("--rows", type=limit, default=10)
    p.set_defaults(fn=github)


def history(a):
    if check_url(a.url) or urlsplit(a.url).query or urlsplit(a.url).fragment:
        raise ValueError("use a public HTTP(S) URL without credentials, query or fragment")
    if not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", a.at):
        raise ValueError("use YYYY, YYYY-MM or YYYY-MM-DD")
    stamp = a.at.replace("-", "")
    requested = datetime.strptime(stamp + "0101"[len(stamp) - 4 :], "%Y%m%d")
    url = "https://archive.org/wayback/available?" + urlencode(
        dict(url=a.url, timestamp=requested.strftime("%Y%m%d"))
    )
    snapshots = transport.request(url).get("archived_snapshots")
    if not isinstance(snapshots, dict):
        raise ValueError("invalid archive response")
    snap = snapshots.get("closest")
    if snap is not None and not isinstance(snap, dict):
        raise ValueError("invalid archive snapshot")
    if not snap or not snap.get("available") or str(snap.get("status")) != "200":
        emit("wayback", url, requested=a.at, status="unknown", snapshot=None)
        return
    link = snap.get("url")
    if check_url(link) or urlsplit(link).netloc != "web.archive.org":
        raise ValueError("unexpected archive link")
    actual = str(snap.get("timestamp", ""))
    if not re.fullmatch(r"\d{14}", actual):
        raise ValueError("invalid capture time")
    datetime.strptime(actual, "%Y%m%d%H%M%S")
    emit(
        "wayback",
        url,
        requested=a.at,
        status="within-period" if actual.startswith(stamp) else "nearby",
        snapshot=dict(url="https:" + link.split(":", 1)[1], timestamp=actual, role="lead"),
        note="Nearest available capture to the start of the period. Open it before quoting.",
    )


def register(sub):
    ops = sub.add_parser("history", help="find archived web pages").add_subparsers(required=True)
    p = ops.add_parser("url", help="send a public URL to Wayback Availability")
    p.add_argument("url")
    p.add_argument("--at", required=True)
    p.set_defaults(fn=history)

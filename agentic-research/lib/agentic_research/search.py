"""Search snippets are leads only."""

import json

from . import routes, transport


def search(a):
    provider = a.provider
    key = transport.key(routes.KEYS["search-" + provider])
    if not 1 <= a.max <= 20:
        raise ValueError("max must be 1–20")
    if provider == "tavily":
        response = transport.request(
            "https://api.tavily.com/search",
            dict(query=a.query, max_results=a.max, search_depth="basic", include_usage=True),
            {"Authorization": "Bearer " + key},
        )
    else:
        response = transport.request(
            "https://api.exa.ai/search", dict(query=a.query, numResults=a.max), {"x-api-key": key}
        )
    if not isinstance(response.get("results"), list):
        raise ValueError("missing search results")
    results = []
    for row in response["results"]:
        if not isinstance(row, dict) or not row.get("url"):
            raise ValueError("invalid result without URL")
        results.append(
            dict(
                title=row.get("title"),
                url=row["url"],
                snippet=row.get("content") or row.get("text") or " ".join(row.get("highlights") or []),
                published=row.get("published_date") or row.get("publishedDate"),
                provider=provider,
                role="lead",
            )
        )
    usage = {k: response[k] for k in ("usage", "credits", "requests", "costDollars") if k in response}
    print(json.dumps(dict(results=results, **usage), indent=2, ensure_ascii=False))


def register(sub):
    p = sub.add_parser("search", help="find web leads through a metered API")
    p.add_argument("query")
    p.add_argument("--provider", choices=["tavily", "exa"], required=True)
    p.add_argument("--max", type=int, default=10)
    p.set_defaults(fn=search)

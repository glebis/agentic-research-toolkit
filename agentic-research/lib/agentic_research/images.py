"""Find image leads, crawl bounded public pages, and cite the source record."""

from collections import deque
from datetime import datetime, timezone
from html.parser import HTMLParser
import ipaddress
import json
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from . import transport, urls

PROVIDERS = ("serpapi", "firecrawl", "brave", "openverse", "commons")
ROUTE = "https://api.firecrawl.dev/v2/"
SCHEMA = "agentic-research/images@1"


def obj(v):
    return v if isinstance(v, dict) else {}


def plain(v):
    return " ".join(v.split()) if isinstance(v, str) and v.strip() else None


def public_url(v):
    # The CLI never connects to these result URLs itself. Reject ambiguous or
    # local-looking inputs before handing a URL to the public scrape provider.
    try:
        if urls.check_url(v) or any(c in v for c in ('\\', '<', '>', '"')):
            return None
        p = urlsplit(v)
        host = (p.hostname or "").rstrip(".")
        if "." not in host or p.port is not None or not host.isascii() or "%" in host:
            return None
        if host.lower().endswith((".local", ".localhost", ".internal", ".test", ".onion")):
            return None
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if host.rsplit(".", 1)[-1].isalpha():
                return urlunsplit(p._replace(fragment=""))
    except (ValueError, TypeError):
        pass
    return None


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def citation(row):
    title = row["title"] or "[Untitled image]"
    person = row["creator"]
    when = f' ({row["date"]})' if row["date"] else ""
    publisher = f' {row["publisher"]}.' if row["publisher"] else ""
    rights = row["rights"]
    label = rights.get("license")
    suffix = "Reuse rights unknown."
    if label:
        link = f' ({rights["license_url"]})' if rights.get("license_url") else ""
        suffix = f'License {rights["status"]}: {label}{link}.'
    return f'{person + ", " if person else ""}{title}{when}.{publisher} {row["source_url"]}. {suffix}'


def image_record(provider, source, image, *, title=None, creator=None,
                 date=None, publisher=None, preview=None, license=None,
                 license_url=None, role="illustration", alt=None, width=None, height=None):
    source, image = public_url(source), public_url(image)
    if not source or not image or source == image:
        return None  # Do not silently substitute the asset URL for the record.
    license = plain(license)
    row = dict(provider=provider, title=plain(title), creator=plain(creator),
               date=plain(date), publisher=plain(publisher), source_url=source,
               image_url=image, thumbnail_url=public_url(preview), alt=plain(alt),
               width=width if type(width) is int and width > 0 else None,
               height=height if type(height) is int and height > 0 else None,
               role=role, source_status="lead", accessed_at=stamp(), quotations=[],
               rights=dict(status="reported" if license else "unknown",
                           license=license, license_url=public_url(license_url)))
    row["citation"] = citation(row)
    return row


def params(url, **values):
    return url + "?" + urlencode(values)


def firecrawl(endpoint, payload):
    token = transport.key("FIRECRAWL_API_KEY")
    result = transport.request(ROUTE + endpoint, payload, {"Authorization": "Bearer " + token})
    if result.get("success") is False:
        raise ValueError(f"Firecrawl {endpoint} failed")
    return obj(result.get("data"))


def entries(value, label):
    if not isinstance(value, list):
        raise ValueError(f"{label} result missing or not a list")
    return [v for v in value if isinstance(v, dict)]


class MetadataText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, text):
        self.parts.append(text)


def metadata_text(value):
    if not isinstance(value, str):
        return None
    parser = MetadataText()
    parser.feed(value)
    parser.close()
    return plain("".join(parser.parts))


def commons_rows(q, limit):
    spec = (dict(titles=q) if q.startswith("File:") else
            dict(generator="search", gsrsearch=q, gsrnamespace=6, gsrlimit=limit))
    doc = transport.request(params(
        "https://commons.wikimedia.org/w/api.php", action="query", **spec, prop="imageinfo",
        iiprop="url|size|extmetadata", iiurlwidth=400,
        iiextmetadatafilter="ObjectName|Artist|DateTimeOriginal|LicenseShortName|LicenseUrl", format="json", formatversion=2))
    pages = obj(doc.get("query")).get("pages", [])
    for page in sorted(entries(pages, "Wikimedia Commons"), key=lambda p: p.get("index", 0)):
        records = entries(page.get("imageinfo", []), "Wikimedia imageinfo")
        if not records:
            continue
        i = records[0]
        meta = obj(i.get("extmetadata"))
        yield image_record("commons", i.get("descriptionurl"), i.get("url"),
                           title=metadata_text(obj(meta.get("ObjectName")).get("value"))
                           or (plain(page.get("title")) or "").removeprefix("File:"),
                           publisher="Wikimedia Commons", preview=i.get("thumburl"),
                           creator=metadata_text(obj(meta.get("Artist")).get("value")),
                           date=metadata_text(obj(meta.get("DateTimeOriginal")).get("value")),
                           width=i.get("width"), height=i.get("height"),
                           license=obj(meta.get("LicenseShortName")).get("value"),
                           license_url=obj(meta.get("LicenseUrl")).get("value"))


def provider_rows(provider, q, limit):
    if provider == "commons":
        yield from commons_rows(q, limit)
    elif provider == "openverse":
        endpoint = params("https://api.openverse.org/v1/images/", q=q, page_size=limit)
        for r in entries(transport.request(endpoint).get("results"), "Openverse"):
            publisher = r.get("source") or r.get("provider")
            lic = plain(r.get("license"))
            vers = plain(r.get("license_version"))
            yield image_record(provider, r.get("foreign_landing_url"), r.get("url"),
                               title=r.get("title"), creator=r.get("creator"), publisher=publisher,
                               license=f"{lic.upper()} {vers}" if lic and vers else lic,
                               license_url=r.get("license_url"), preview=r.get("thumbnail"),
                               width=r.get("width"), height=r.get("height"))
    elif provider == "firecrawl":
        results = firecrawl("search", dict(query=q, sources=["images"], limit=limit))
        for r in entries(results.get("images"), "Firecrawl Images"):
            yield image_record(provider, r.get("url"), r.get("imageUrl"), title=r.get("title"),
                               width=r.get("imageWidth"), height=r.get("imageHeight"))
    elif provider == "brave":
        endpoint = params("https://api.search.brave.com/res/v1/images/search", q=q,
                          count=limit, safesearch="strict")
        token = transport.key("BRAVE_SEARCH_API_KEY")
        records = transport.request(endpoint, headers={"X-Subscription-Token": token})
        for r in entries(records.get("results"), "Brave Images"):
            original = obj(r.get("properties"))
            yield image_record(provider, r.get("url"), original.get("url"),
                               title=r.get("title"), publisher=r.get("source"),
                               preview=obj(r.get("thumbnail")).get("src"),
                               width=original.get("width"), height=original.get("height"))
    else:
        token = transport.key("SERPAPI_API_KEY")
        endpoint = params("https://serpapi.com/search.json", engine="google_images",
                          q=q, safe="active", api_key=token)
        records = transport.request(endpoint)
        for r in entries(records.get("images_results"), "SerpApi"):
            yield image_record(provider, r.get("link"), r.get("original"), title=r.get("title"),
                               publisher=r.get("source"), preview=r.get("thumbnail"),
                               width=r.get("original_width"), height=r.get("original_height"))


def resolved(page, v):
    try:
        return public_url(urljoin(page, v)) if isinstance(v, str) else None
    except ValueError:
        return None


def crawl(seed, limit, max_pages):
    seed = public_url(seed)
    if not seed:
        raise ValueError("crawl requires a public HTTP(S) page URL, no credentials or custom port")
    origin = urlsplit(seed)[:2]
    queue = deque([seed])
    seen, pages, items = {seed}, [], []
    while queue and len(pages) < max_pages and len(items) < limit:
        url = queue.popleft()
        try:
            data = firecrawl("scrape", dict(
                url=url, onlyMainContent=False, formats=[{"type": "images", "detailed": True}, "links"]))
            meta = obj(data.get("metadata"))
            page = public_url(meta.get("sourceURL") or meta.get("url"))
            if not page or urlsplit(page)[:2] != origin:
                raise ValueError("scrape did not establish a source on the requested origin")
            if meta.get("statusCode", 200) != 200:
                raise ValueError("source page did not return HTTP 200")
            details = {resolved(page, d.get("url")): d for d in
                       entries(data.get("imageDetails", []), "Firecrawl imageDetails")}
            images = data.get("images")
            if not isinstance(images, list):
                raise ValueError("Firecrawl scrape did not return an image list")
            rows = (
                image_record("firecrawl-crawl", page, image, alt=obj(details.get(image)).get("alt"))
                for image in dict.fromkeys(resolved(page, v) for v in images)
            )
            items.extend(r for r in rows if r)
            pages.append(dict(requested=url, source_url=page, status="read"))
            seen.add(page)
            if isinstance(data.get("links"), list):
                for v in data["links"]:
                    link = resolved(page, v)
                    if (link and not urlsplit(link).query and urlsplit(link)[:2] == origin
                            and link not in seen and len(queue) + len(pages) < max_pages):
                        seen.add(link)
                        queue.append(link)
        except ValueError as exc:
            pages.append(dict(requested=url, status="failed", message=str(exc)))
    if not any(p["status"] == "read" for p in pages):
        raise ValueError(f"no source pages read ({pages[0]['message']})")
    return items[:limit], pages


def output(a, results, **extra):
    unique = {}
    for r in results:
        if not r:
            continue
        r["role"] = a.role
        if r["provider"] == "firecrawl-crawl":
            r["source_status"] = "page-read"
        unique.setdefault((r["source_url"], r["image_url"]), r)
        if len(unique) >= a.max:
            break
    print(json.dumps(dict(schema=SCHEMA, results=list(unique.values()), **extra),
                     ensure_ascii=False, indent=2))


def cmd_search(a):
    if not a.query.strip() or len(a.query) > 400 or len(a.query.split()) > 50:
        raise ValueError("query must be 1–400 characters and at most 50 words")
    validate_limits(a)
    output(a, provider_rows(a.provider, a.query, a.max), provider=a.provider, query=a.query)


def validate_limits(a):
    if not 1 <= a.max <= 30:
        raise ValueError("max must be 1–30")


def cmd_crawl(a):
    validate_limits(a)
    if not 1 <= a.pages <= 10:
        raise ValueError("pages must be 1–10")
    rows, pages = crawl(a.url, a.max, a.pages)
    output(a, rows, pages=pages)


def cmd_cite(a):
    with open(a.file, encoding="utf-8") as f:
        doc = obj(json.load(f))
    rows = doc.get("results")
    if doc.get("schema") != SCHEMA or not isinstance(rows, list) or not 1 <= a.result <= len(rows):
        raise ValueError("select a valid one-based result from an ar images result file")
    row = obj(rows[a.result - 1])
    source = public_url(row.get("source_url"))
    if not source:
        raise ValueError("result has no valid original page")
    row.setdefault("quotations", [])
    for field in ("title", "creator", "date", "publisher"):
        v = getattr(a, field)
        if v is not None:
            row[field] = plain(v)
    row["citation"] = citation(row)
    if a.quote is not None:
        if not a.quote.strip() or len(a.quote) > 1000 or not a.locator:
            raise ValueError("a quotation needs 1–1,000 characters and --locator")
        data = firecrawl("scrape", dict(url=source, formats=["markdown"], onlyMainContent=False))
        meta = obj(data.get("metadata"))
        if (public_url(meta.get("sourceURL") or meta.get("url")) != source
                or meta.get("statusCode", 200) != 200):
            raise ValueError("cannot verify a quotation against a different or unavailable source page")
        body = data.get("markdown")
        offset = body.find(a.quote) if isinstance(body, str) else -1
        if offset < 0:
            raise ValueError("quotation did not match the retrieved original verbatim")
        row["source_status"] = "page-read"
        row["quotations"].append(dict(text=a.quote, kind=a.kind, locator=a.locator, source_url=source,
                                       character_offset=offset, checked_at=stamp(), status="verbatim-match"))
    print(json.dumps(row, ensure_ascii=False, indent=2))


def register(sub):
    p = sub.add_parser("images", help="find, crawl and cite image sources")
    choices = p.add_subparsers(dest="image_action", required=True)
    s = choices.add_parser("search", help="query exactly one image provider")
    s.add_argument("query")
    s.add_argument("--provider", choices=PROVIDERS, required=True)
    s.set_defaults(fn=cmd_search)
    c = choices.add_parser("crawl", help="extract images from public pages through Firecrawl")
    c.add_argument("url")
    c.add_argument("--pages", type=int, default=1, help="same-origin page budget, 1–10")
    c.set_defaults(fn=cmd_crawl)
    for parser in (s, c):
        parser.add_argument("--max", type=int, default=10)
        parser.add_argument("--role", choices=("illustration", "evidence"), default="illustration",
                            help="intended use only; never verifies an image as evidence")
    k = choices.add_parser("cite", help="read a normalized record or verify an exact quotation")
    k.add_argument("file")
    k.add_argument("--result", type=int, default=1, help="one-based result number")
    k.add_argument("--quote", help="literal excerpt to check against original via Firecrawl")
    k.add_argument("--kind", choices=("caption", "rights"), default="caption")
    k.add_argument("--locator", help="visible label or section where the text occurs")
    for field in ("title", "creator", "date", "publisher"):
        k.add_argument("--" + field, help="correct this field using the original record")
    k.set_defaults(fn=cmd_cite)

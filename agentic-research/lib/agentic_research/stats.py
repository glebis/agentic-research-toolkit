"""Small local discovery catalogue and bounded official statistics requests."""

import json
import re
from urllib.parse import urlencode

from . import jsonstat, public, transport

CATALOGUE = [
    ("eurostat", "isoc_eb_ai", "AI adoption by enterprises / использование ИИ в компаниях"),
    ("eurostat", "demo_pjan", "Population on 1 January / население"),
    ("eurostat", "nama_10_gdp", "GDP and main components / ВВП"),
    ("eurostat", "une_rt_a", "Annual unemployment / безработица"),
    ("worldbank", "SP.POP.TOTL", "Total population / население"),
    ("worldbank", "NY.GDP.MKTP.CD", "GDP in current US dollars / ВВП"),
    ("worldbank", "IT.NET.USER.ZS", "Internet users, percent of population / интернет"),
    ("worldbank", "SL.UEM.TOTL.ZS", "Unemployment, modeled ILO estimate / безработица"),
]


def search(a):
    hits = [
        dict(provider=p, code=c, label=label)
        for p, c, label in CATALOGUE
        if all(
            token in (c + " " + label).casefold().split() or token in c.casefold()
            for token in a.query.casefold().split()
        )
    ]
    print(json.dumps(dict(scope="local starter catalogue", results=hits), ensure_ascii=False, indent=2))


def compare(a):
    countries = list(dict.fromkeys(c.strip().upper() for c in a.countries.split(",")))
    if not 1 <= len(countries) <= 20 or not all(re.fullmatch("[A-Z][A-Z0-9_]{1,14}", c) for c in countries):
        raise ValueError("use up to 20 comma-separated country codes")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", a.code):
        raise ValueError("invalid series code")
    if a.years:
        if not re.fullmatch(r"\d{4}(:\d{4})?", a.years):
            raise ValueError("expected YYYY or YYYY:YYYY")
        years = a.years.split(":")
        if not 0 <= int(years[-1]) - int(years[0]) < 100:
            raise ValueError("choose a range of up to 100 years in ascending order")
    if a.provider == "worldbank":
        if a.filter:
            raise ValueError("--filter applies only to Eurostat")
        params = {"date": a.years} if a.years else {"mrnev": 1}
        params["format"] = "json"
        if a.years and int(years[-1]) - int(years[0]) >= 50:
            params["per_page"] = 100
        # A separate URL for each geography also avoids ambiguous multi-country timeouts.
        urls, metadata, results, missing = {}, {}, [], []
        failures = {}
        partial = False
        for country in countries:
            url = f"https://api.worldbank.org/v2/country/{country}/indicator/{a.code}?" + urlencode(params)
            urls[country] = url
            try:
                data = transport.request(url, expect_list=True)
            except ValueError as exc:
                failures[country] = str(exc)
                missing.append(country)
                continue
            if (
                not isinstance(data, list)
                or len(data) != 2
                or not isinstance(data[0], dict)
                or data[0].get("message")
                or not isinstance(data[1], (list, type(None)))
            ):
                raise ValueError(f"invalid World Bank response for {country}, check indicator and geography")
            metadata[country] = data[0]
            series = public.rows({"records": data[1] or []}, "records")
            if not series or not any(row.get("value") is not None for row in series):
                missing.append(country)
            for row in series:
                if (
                    not isinstance(row.get("indicator"), dict)
                    or row["indicator"].get("id") != a.code
                    or not row.get("date")
                ):
                    raise ValueError("unexpected World Bank indicator or missing date")
                results.append(dict(row, requested_country=country))
            partial |= int(data[0].get("pages", 1)) > 1
            if a.years:
                partial |= {str(y) for y in range(int(years[0]), int(years[-1]) + 1)} - {
                    row["date"] for row in series
                } != set()
        if not metadata:
            raise ValueError(f"World Bank failed for all requested countries: {failures}")
        public.emit(
            a.provider,
            list(urls.values())[0] if len(urls) == 1 else None,
            urls=urls,
            results=results,
            metadata=metadata,
            missing_countries=missing,
            failures=failures,
            partial=partial or bool(missing) or any(row.get("value") is None for row in results),
            note="Compare matching years and units. Missing country rows are unknown.",
        )
        return
    params = {"lang": "EN", "geo": countries}
    if not a.years:
        params["lastTimePeriod"] = 1
    elif len(years) == 1:
        params["time"] = years[0]
    else:
        params.update(sinceTimePeriod=years[0], untilTimePeriod=years[-1])
    for spec in a.filter:
        name, sep, value = spec.partition("=")
        name = name.lower()
        if (
            not sep
            or not re.fullmatch("[a-z][a-z0-9_]*", name)
            or not value
            or name
            in {
                "geo",
                "time",
                "lang",
                "sincetimeperiod",
                "untiltimeperiod",
                "lasttimeperiod",
                "format",
                "geolevel",
            }
        ):
            raise ValueError("use a dataset dimension such as --filter sex=T")
        params.setdefault(name, []).append(value)
    url = (
        "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
        + a.code
        + "?"
        + urlencode(params, doseq=True)
    )
    data = transport.request(url)
    results = jsonstat.observations(data)
    labels = {k: v["category"].get("label", {}) for k, v in data["dimension"].items() if k in data["id"]}
    public.emit(
        a.provider,
        url,
        results=results,
        labels=labels,
        updated=data.get("updated"),
        dataset=data.get("label"),
        note="Match all dimensions, units and flags. Null cells are unknown.",
    )


def register(sub):
    ops = sub.add_parser("stats", help="official statistical series").add_subparsers(required=True)
    p = ops.add_parser("search", help="search the small built-in catalogue offline")
    p.add_argument("query")
    p.set_defaults(fn=search)
    p = ops.add_parser("compare", help="request a dataset or indicator by code")
    p.add_argument("code")
    p.add_argument("--provider", choices=["eurostat", "worldbank"], default="eurostat")
    p.add_argument("--countries", required=True)
    p.add_argument("--years", help="YYYY or YYYY:YYYY, otherwise most recent")
    p.add_argument("--filter", action="append", default=[], help="Eurostat DIMENSION=VALUE, repeatable")
    p.set_defaults(fn=compare)

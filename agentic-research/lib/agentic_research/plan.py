"""Deterministic local planning. A plan never invokes a provider."""

import json
import re
import shlex

from . import routes


def build(question):
    q = question.strip()
    if not q:
        raise ValueError("a research question is required")
    catalogue = {r["id"]: r for r in routes.detect()}
    steps = []

    def add(route, purpose, *args):
        row = catalogue[route]
        steps.append(
            dict(
                route=route,
                purpose=purpose,
                cost=row["cost"],
                status=row["status"],
                command=shlex.join(["ar", *args]) if args else None,
            )
        )

    def matches(pattern):
        return re.search(pattern, q, re.I)

    doi = matches(r"\b10\.\d{4,9}/[^\s]+")
    url = matches(r"https?://[^\s]+")
    year = matches(r"\b(?:19|20)\d\d(?:-\d{2}(?:-\d{2})?)?\b")
    europe = matches(r"europe|germany|france|\beu\b|eurostat|европ|\bес\b|германи|франци")
    ai_business = matches(r"\b(ai|ии)\b") and matches(
        r"adoption|enterprise|business|компани|внедрен|предприяти"
    )
    if doi:
        identifier = doi.group().rstrip(".,;?!")
        add("papers-crossref", "Compare both indexes and check the publisher.", "papers", "doi", identifier)
    elif ai_business or matches(
        r"paper|study|studies|research|journal|literature|academic|стать|исследован|публикаци|научн"
    ):
        add("papers-openalex", "Identify relevant papers and record their DOIs.", "papers", "search", q)
    if steps:
        identifier = identifier if doi else "DOI"
        add(
            "papers-retractions",
            "Check notices before relying on a paper.",
            "papers",
            "retractions",
            identifier,
        )
        add(
            "papers-semantic",
            "Read citing contexts and look for contrary evidence.",
            "papers",
            "citations",
            identifier,
        )
    if europe and ai_business:
        years = re.findall(r"\b(?:19|20)\d{2}\b", q)
        period = ":".join(sorted(set(years))[:2]) or "2021:2025"
        countries = [
            code
            for code, pattern in (("DE", r"germany|германи"), ("FR", r"france|франци"))
            if matches(pattern)
        ]
        geography = ",".join(countries) or "EU27_2020"
        add(
            "stats-eurostat",
            "Use the proposed geography and years as a starting point for firms with 10+ employees in covered sectors. Match survey definitions and compare percentage-point changes per year across uneven intervals.",
            "stats",
            "compare",
            "isoc_eb_ai",
            "--countries",
            geography,
            "--filter",
            "indic_is=E_AI_TANY",
            "--filter",
            "size_emp=GE10",
            "--filter",
            "unit=PC_ENT",
            "--years",
            period,
        )
    elif europe or matches(
        r"statistic|\brate\b|percent|adoption|gdp|growth|population|trend|countr|world bank|статист|процент|рост|динамик|ввп|населен|стран|дол[яи]"
    ):
        keyword = next(
            (
                term
                for pattern, term in [
                    (r"gdp|ввп", "GDP"),
                    (r"population|населен", "population"),
                    (r"unemployment|безработ", "unemployment"),
                    (r"internet|интернет", "internet"),
                ]
                if matches(pattern)
            ),
            "",
        )
        if europe:
            add(
                "stats-eurostat",
                "Choose an EU dataset, population and unit. Narrow by country and time.",
                "stats",
                "search",
                keyword,
            )
        if not europe or keyword or matches(r"world bank|worldwide|миров"):
            add(
                "stats-worldbank",
                "Match years, units and country codes. Use stats compare CODE --provider worldbank --countries DE,FRA after choosing an indicator.",
                "stats",
                "search",
                keyword,
            )
    if matches(r"github|complaint|issue|bug\b|developer|open.source|жалоб|ошибк|разработчик"):
        add(
            "firsthand-github",
            "Inspect original issues and maintainer replies.",
            "firsthand",
            "search",
            q,
            "--source",
            "github",
        )
    if matches(r"deep research|глубокое исследование"):
        add(
            "dr-app-gemini",
            "Optional offline handoff. Review the brief before choosing a service and submitting manually.",
            "dr",
            "open",
            "--app",
            "gemini",
            "--prompt",
            "BRIEF.txt",
            "--print-only",
        )
        if catalogue["dr-openrouter-api"]["status"] == "ready":
            add("dr-openrouter-api", "Preview optional paid research. Verify the cited originals.",
                "dr", "start", "--provider", "openrouter", "--prompt", "BRIEF.txt", "--out", "job")
    if matches(r"archive|histor|previous|changed|last year|архив|раньше|изменил|прошл|истори") or (
        url and year
    ):
        add(
            "history-wayback",
            "Check the actual capture date before quoting.",
            "history",
            "url",
            url.group().split("?")[0].split("#")[0] if url and "@" not in url.group() else "URL",
            "--at",
            year.group() if year else "YYYY-MM",
        )
    if matches(
        r"graphics?|image|illustrat|visual|art direction|poster|референс|график[аиу]|иллюстрац|визуал|плакат"
    ):
        steps.append(
            dict(
                route="visual-references",
                status="manual",
                cost="local review, external search requires approval",
                purpose="Review supplied work first. Find a close example, a different medium and a reversed hierarchy. Record original links, inspected details and reuse rights separately.",
                command=None,
            )
        )
    add("web-builtin", "Open primary sources, record dates, exact fields or quotes, and flag gaps.")
    return dict(
        question=q,
        executed=False,
        planning_cost_usd=0,
        steps=steps,
        review="Replace placeholders and remove private details before running commands. Check claims with ar check LEDGER.",
    )


def run(a):
    plan = build(a.question)
    if a.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    print("Local plan only. No requests sent.\n" + plan["question"])
    for i, step in enumerate(plan["steps"], 1):
        print(f"{i}. {step['route']} ({step['status']}, {step['cost']}) — {step['purpose']}")
        if step["command"]:
            print("   " + step["command"])
    print(plan["review"])


def register(sub):
    p = sub.add_parser("plan", help="draft a research plan offline in English or Russian")
    p.add_argument("question")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=run)

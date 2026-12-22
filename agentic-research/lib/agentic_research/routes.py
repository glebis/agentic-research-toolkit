"""Which research routes this machine can run, and how to enable the rest.

Reads environment variables, PATH and skill folders only: no network, and key values are never
printed. A route is one of:
  built-in      Claude's own tools (web search and fetch); nothing to set up
  ready         local prerequisites appear satisfied
  needs-key     set the named environment variable (an empty value counts as unset)
  not-installed install the named skill or CLI
  assisted      a subscription app you run yourself: the toolkit prepares the prompt and opens
                the app, you press send and export, the toolkit imports and checks the result
"""
import json
import os
import shutil
from pathlib import Path

READY_NOTE = (
    "'ready' means local prerequisites appear to be satisfied. "
    "Credentials and service availability are not verified."
)

APPS = {
    "chatgpt": ("ChatGPT / GPT Pro Deep Research", "https://chatgpt.com/"),
    "gemini": ("Gemini Deep Research", "https://gemini.google.com/app"),
    "claude": ("Claude Research (claude.ai)", "https://claude.ai/new"),
    "perplexity": ("Perplexity Research", "https://www.perplexity.ai/"),
}

# id, kind, label, cost note
ROUTES = [
    ("web-builtin", "web search", "Claude web search and fetch", "included in Claude"),
    ("search-tavily", "web search", "Tavily search API", "free tier, then paid"),
    ("search-exa", "web search", "Exa search API", "free tier, then paid"),
    ("images-serpapi", "images", "SerpApi Google Images", "quota / metered"),
    ("images-firecrawl", "images", "Firecrawl Images and page crawl", "quota / metered"),
    ("images-brave", "images", "Brave Image Search", "requires image-enabled plan"),
    ("images-openverse", "images", "Openverse images", "public quota"),
    ("images-commons", "images", "Wikimedia Commons", "public quota"),
    ("fetch-firecrawl", "page fetch", "Firecrawl (fetch cited pages: ar run fetch)", "about 1 credit per page"),
    ("papers-openalex", "papers", "OpenAlex scholarly API", "free, no key"),
    ("papers-crossref", "papers", "Crossref DOI metadata", "free, no key"),
    ("papers-semantic", "papers", "Semantic Scholar", "public quota"),
    ("papers-retractions", "papers", "Crossref / Retraction Watch", "public quota"),
    ("stats-eurostat", "statistics", "Eurostat", "free"),
    ("stats-worldbank", "statistics", "World Bank", "free"),
    ("history-wayback", "history", "Wayback Machine", "public quota"),
    ("dr-openai-api", "deep research", "OpenAI Deep Research API", "paid per run"),
    ("dr-openrouter-api", "deep research", "OpenRouter research API", "paid inference and search"),
] + [(f"dr-app-{k}", "deep research", v[0], "your subscription") for k, v in APPS.items()] + [
    ("firsthand-github", "firsthand accounts", "GitHub public issues", "public quota"),
    ("firsthand-last30days", "firsthand accounts", "last30days (Reddit, Hacker News, more)", "free; some sources need keys"),
]

KEYS = {"images-serpapi": "SERPAPI_API_KEY", "images-firecrawl": "FIRECRAWL_API_KEY",
        "images-brave": "BRAVE_SEARCH_API_KEY", "search-tavily": "TAVILY_API_KEY", "search-exa": "EXA_API_KEY", "dr-openai-api": "OPENAI_API_KEY",
        "dr-openrouter-api": "OPENROUTER_API_KEY"}
SKILL_DIRS = (".claude/skills", ".agents/skills")


def has_key(env, name):
    return bool((env.get(name) or "").strip())


def find_skill(home, name):
    for base in SKILL_DIRS:
        d = Path(home) / base / name
        if (d / "SKILL.md").exists():
            return d
    plugins = Path(home) / ".claude" / "plugins"
    if plugins.is_dir():
        for hit in plugins.glob(f"**/skills/{name}/SKILL.md"):
            return hit.parent
    return None


def status_of(rid, env, which, home):
    """(status, how) for one route."""
    if rid == "web-builtin":
        return "built-in", "Claude's WebSearch and WebFetch tools; snippets are leads, open the page"
    if rid.startswith("papers-"):
        return "ready", "public API, no key; use ar papers"
    if rid.startswith("stats-"):
        return "ready", "ar stats compare --provider " + rid[6:]
    if rid == "history-wayback":
        return "ready", "ar history url URL --at YYYY-MM"
    if rid == "firsthand-github":
        return "ready", "ar firsthand search QUERY --source github"
    if rid in ("images-openverse", "images-commons"):
        return "ready", "public API, no key"
    if rid in KEYS:
        k = KEYS[rid]
        return ("ready", f"{k} is set") if has_key(env, k) else ("needs-key", f"set {k}")
    if rid == "fetch-firecrawl":
        if which("firecrawl"):
            return "ready", "firecrawl CLI on PATH"
        if has_key(env, "FIRECRAWL_API_KEY"):
            return "ready", "FIRECRAWL_API_KEY is set"
        return "needs-key", "install the firecrawl CLI or set FIRECRAWL_API_KEY"
    if rid.startswith("dr-app-"):
        url = APPS[rid[len("dr-app-"):]][1]
        return "assisted", f"you press send in {url} and export; the toolkit imports and checks"
    if rid == "firsthand-last30days":
        d = find_skill(home, "last30days")
        if d:
            return "ready", f"skill at {d}"
        return "not-installed", "install the last30days skill (github.com/mvanhorn/last30days-skill)"
    raise KeyError(rid)


def detect(env=None, which=None, home=None):
    env = os.environ if env is None else env
    which = which or shutil.which
    home = Path.home() if home is None else Path(home)
    rows = []
    for rid, kind, label, cost in ROUTES:
        status, how = status_of(rid, env, which, home)
        rows.append({"id": rid, "kind": kind, "label": label, "status": status, "cost": cost, "how": how})
    return rows


def cmd_routes(a, env=None, which=None, home=None):
    rows = detect(env, which, home)
    if a.json:
        print(json.dumps({"routes": rows}, indent=2, ensure_ascii=False))
        return
    print(READY_NOTE)
    width = max(len(r["label"]) for r in rows)
    kind = None
    for r in rows:
        if r["kind"] != kind:
            kind = r["kind"]
            print(f"\n{kind}")
        print(f"  {r['label']:<{width}}  {r['status']:<13}  {r['how']}")


def register(sub):
    p = sub.add_parser("routes", help="check local prerequisites for research routes", epilog=READY_NOTE)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_routes)

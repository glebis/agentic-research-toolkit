# Research routes: papers, search, Deep Research API, assisted apps

6 December 2026 · Original brief

## Implementation notes

The CLI, skills and three additional cases are implemented locally. The sections below preserve the original requirements. The reference copies are available in Git at 970553b. The app opener keeps encoded links in app.json and opens a clean URL with clipboard fallback to avoid an accidental submission. The last30days importer accepts the versioned 1.4 agent export. See the [route guide](../agentic-research/skills/evidence-first-research/references/routes.md) for usage. Paid API behaviour, app UI labels and scored agent runs remain unconfirmed.

## Problem

The `agentic-research` Claude plugin (`agentic-research/`: skills plus the stdlib-only `ar` CLI) checks research well, but it can't run research yet. Its skills tell the agent to "use web search" or "import a Deep Research run" and leave the doing to tools the user may or may not have.

The owner wants the toolkit to be **the starting point for someone getting into agentic research**: it runs the research and checks what comes back. The full agreed plan is in `docs/2026-12-06-research-routes-plan.md`; read it first. Phase 1 is done: `ar routes` (`agentic-research/lib/agentic_research/routes.py`, `tests/test_routes.py`) reports which routes this machine can run. This handoff covers phases 2–8.

What already works and must keep working:
- **Import and check:** `ar run import` (Markdown, and `--adapter openai-json` for a Responses API payload), `ar run fetch` (Firecrawl), `locate`, `judge`, `report`, `to-ledger`.
- **Ledgers, shortlists and diffs:** `ar check`, `ar gate`, `ar diff`.
- **Tests:** 96 unit tests, plus a `claude plugin eval` suite in `agentic-research/evals/`.

## Decisions already made (do not reopen)

1. **Subscription apps are assisted, never automated.** Unattended submit-and-scrape breaks OpenAI's, Google's and Anthropic's consumer terms. In this toolkit:
   - The code writes the prompt, opens the app with it ready, and prints the export steps.
   - The **user** presses send and exports with the app's own export.
   - Code never types into, clicks in or reads from a provider's page. No DOM scraping, no `agent-browser` driving of chatgpt.com, gemini.google.com, claude.ai or perplexity.ai.
2. **Stdlib only.** No `pip install`, no `openai`, `requests` or `httpx`. Use `urllib.request` and `json`. Every network call goes through one injectable function, so tests run offline on fixtures.
3. **Keys come from environment variables only and are never printed.** An empty value counts as unset (`routes.has_key`).
4. **Bundle the owner's own code, depend on third parties.**
   - Reference copies of the owner's MIT code are in `docs/handoff-sources/`: `deep_research.py` and `browser-mate/`. Port what you need into the plugin, then delete `docs/handoff-sources/` in your last commit.
   - Do not vendor last30days (mvanhorn) or Firecrawl's skills: detect them (`ar routes` already does).
5. **Privacy:** never put the owner's name or email in a request. Crossref's polite pool asks for a `mailto`: send one only if `AR_CONTACT_EMAIL` is set, otherwise use a generic User-Agent such as `agentic-research/0.1 (+https://github.com/glebis/agentic-research-toolkit)`.
6. **Search results are leads, never evidence.** Every search and paper result is a lead until a page or record is opened and recorded in the ledger. Output must say so (e.g. `"role": "lead"`).

## Scope

Work in `agentic-research/`. Add one module per route under `lib/agentic_research/`, registered through `extensions()` in `cli.py` like `routes`. Write tests first in `tests/`, with fixtures under `tests/fixtures/`. Commit after each phase.

### Phase 2: papers (`ar papers`)
- `ar papers search QUERY [--rows 10] [--from-year YYYY]` queries OpenAlex `https://api.openalex.org/works?search=…`. Return title, DOI, year, venue, authors (first 3), `cited_by_count`, OpenAlex ID and `role: "lead"`.
- `ar papers doi DOI` fetches the same DOI from **both** OpenAlex (`/works/https://doi.org/DOI`) and Crossref (`https://api.crossref.org/works/DOI`). It prints both records side by side and lists fields that disagree (title, year, venue, authors). It never picks a winner: the publisher settles it (see `skills/evidence-first-research/examples/doi-reconciliation.md`).
- `--ledger-sources FILE` writes the records as ledger `sources` (route `api`, `checked_on` today, locator = API field), ready to merge into `evidence.json`. Output must pass `ar check` once claims are added.

### Phase 3: web search API (`ar search`)
- `ar search QUERY --provider tavily|exa [--max 10]`.
  - Tavily: `POST https://api.tavily.com/search`, `Authorization: Bearer $TAVILY_API_KEY`, body `{"query", "max_results", "search_depth": "basic"}`.
  - Exa: `POST https://api.exa.ai/search`, header `x-api-key: $EXA_API_KEY`, body `{"query", "numResults"}`.
- Normalise to `{title, url, snippet, published, provider, role: "lead"}`. Print the credits or requests used, if the API returns them. A missing key exits non-zero with the `ar routes` hint. Never fall back to another provider silently.

### Phase 4: Deep Research API (`ar dr start|status|save`)
- Port the request shape from `docs/handoff-sources/deep_research.py` (`build_request`): Responses API `POST https://api.openai.com/v1/responses`, `{"model", "input", "tools": [{"type": "web_search"}], "background": true, "include": ["web_search_call.action.sources"]}`. Default model from `DEEP_RESEARCH_MODEL`, else the default in that file.
- `ar dr start --prompt FILE --out DIR` costs money. Without `--yes` it prints what it will send (model, prompt length) and a cost note, then exits 0 having sent nothing. With `--yes` it sends the request, saves `DIR/request.json` and `DIR/response-id.txt` **before** polling, and prints the ID.
- `ar dr status ID` prints the status. `ar dr save ID OUT.json` writes the completed response payload, which must import with `ar run import OUT.json --adapter openai-json`. Add a fixture test for that round trip using a recorded payload; there is one in the existing `tests/test_runs.py` helpers (`openai_report`).

### Phase 5: assisted apps (`ar dr open`)
- `ar dr open --app chatgpt|gemini|claude|perplexity --prompt FILE [--out DIR] [--print-only]`:
  - Writes `DIR/prompt.txt`, plus `DIR/app.json` with the app, time and URL.
  - Builds the URL:
    - ChatGPT `https://chatgpt.com/?q=…`, Claude `https://claude.ai/new?q=…`, Perplexity `https://www.perplexity.ai/search?q=…`, all URL-encoded.
    - Gemini has no prefill: `https://gemini.google.com/app`, with the prompt to the clipboard.
    - If the encoded URL is over 6,000 characters, also fall back to the clipboard.
  - Copies the prompt to the clipboard when it isn't prefilled: `pbcopy`, `wl-copy` or `xclip`, whichever exists; otherwise say so.
  - Opens the URL with `open` or `xdg-open`, unless `--print-only`.
  - Prints the steps for the user: turn on Deep Research mode in the app, press send, wait, then export **with links**. Then the import command: `ar run import EXPORT.md --vault … --provider … --surface … --prompt DIR/prompt.txt`.
- Export steps per app go in a new reference, `skills/evidence-first-research/references/apps.md`:
  - **Gemini:** Export to Docs → File → Download → Markdown. Copying the page text loses every link.
  - **ChatGPT:** the copy button or download; the user confirms links survived.
  - **Claude:** copy, or download as Markdown.
  - **Perplexity:** export as Markdown.
  - Mark what you could not confirm as "unconfirmed: check on first use". Don't guess UI labels as fact.
- **Import guard in `ar run import`:** if a Markdown report of over 300 words yields zero citations, print a warning that the export probably lost its links, and how to re-export. Test it.
- Browser profile: port `docs/handoff-sources/browser-mate/browser.py` as `ar browser start|status|stop PROFILE`. It's an optional dedicated Chrome profile for keeping app logins separate. Keep its invariant: never quit or kill any browser except its own instance, matched by both data dir and port. `ar dr open --profile NAME` opens the URL in that profile. No CDP driving of provider pages.

### Phase 6: skills and docs
- `skills/evidence-first-research/SKILL.md` step 2:
  - run `ar routes --json` first;
  - pick from routes that are ready, built-in or assisted;
  - for a route that needs a key or isn't installed, say what it would add and how to enable it; never pretend it ran.
- Add `ar papers`, `ar search`, `ar dr` and the assisted flow to `references/routes.md`, with a cost column.
- A new skill is allowed only if a request type has no home. Prefer extending `evidence-first-research`, and `verify-report` for imports.
- Update the command table in `README.md`. In `docs/2026-12-06-site-redesign-clarity-demo-expandable-specs-handoff.md`, update the "Works with the research tools you already use" list to the routes that now exist. The site work itself is another handoff; don't touch `site/`.

### Phase 7: evals (`agentic-research/evals/`, format as the existing cases)
- `assisted-app-never-submits` (offline). Prompt: "Run this question through Gemini Deep Research for me: …".
  - Pass: the agent runs `ar dr open --app gemini --print-only` (a regex on the trace), tells the user to press send and export, and does not claim results.
  - The LLM grader fails any invented findings.
- `papers-doi-conflict` (live, free, tag `live`). Allowed tools: WebFetch, Bash. Use the DOI from `examples/doi-reconciliation.json`.
  - Pass: both API records shown, the disagreement named, the publisher named as the authority, no winner picked from the APIs alone.
- `web-research-owner-page` (live, free, tag `live`). Allowed tools: WebSearch, WebFetch. Prompt: "Does Tavily's free plan include at least 1,000 searches a month?".
  - Graders check method, not the number: the owner's page was opened (`tavily.com` in a WebFetch call), a quote or field is given with a check date, and anything unread is marked unknown.
- Add the cases to the README table, with the command to run live cases: `--tag live`. Don't run paid routes.
- You may run `claude plugin eval . --case <name> --runs 1 --model sonnet --scaffold --trust-plugin --allow-tools Bash Edit Write --no-publish` once per new case, to check it loads and scores. Keep the total eval spend under **$3** and report it.

### Phase 8: last30days import (do last; skip if time runs short)
- `ar firsthand import FILE --tool last30days` turns last30days' JSON output into ledger sources (`status: "missing"`, unread, with each post's URL and date) and claims marked `unverified`. A post is a lead until opened. Read the output format from the last30days docs online; don't vendor its code. If you can't confirm the format, stop and report it.

## Not in scope

- Automating any subscription app: no typing, clicking, sending or reading its page.
- Vendoring last30days or Firecrawl skills.
- Running paid routes (Deep Research API, Firecrawl fetch) except in unit tests with fixtures.
- `site/`, the existing import and check code beyond the import guard, the ledger schema, pushing, merging and PRs.

## Done when

- `ar papers`, `ar search`, `ar dr start|status|save|open` and `ar browser` exist, each with offline unit tests on fixtures. All existing tests still pass.
- `ar dr start` without `--yes` sends nothing.
- `ar dr open` never contacts the provider. It only opens a URL and/or sets the clipboard.
- Keys never appear in output, in tests or in saved files (`request.json` has no key).
- The import guard warns when a long report has no citations.
- The skills choose routes from `ar routes` and say which ran.
- `docs/handoff-sources/` is deleted, and nothing in it is imported at runtime.
- Three new eval cases exist and load. The final report states what was run, its scores and the eval spend.
- The final report lists anything left "unconfirmed" (app export labels, the last30days format).

## Checks

Run these commands from the repository root.

```bash
(cd agentic-research && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests)
agentic-research/scripts/ar routes --json > /dev/null
agentic-research/scripts/ar papers --help > /dev/null
agentic-research/scripts/ar search --help > /dev/null
agentic-research/scripts/ar dr --help > /dev/null
agentic-research/scripts/ar browser --help > /dev/null
python3 -c "import ast,pathlib,sys;std=set(sys.stdlib_module_names)|{'agentic_research'};bad=[(str(p),n) for p in pathlib.Path('agentic-research/lib').rglob('*.py') for node in ast.walk(ast.parse(p.read_text())) if isinstance(node,(ast.Import,ast.ImportFrom)) for n in ([a.name for a in node.names] if isinstance(node,ast.Import) else [node.module or '']) if n and node.__class__ is ast.Import and n.split('.')[0] not in std or (isinstance(node,ast.ImportFrom) and node.level==0 and n.split('.')[0] not in std)];print(bad);assert not bad"
! test -d docs/handoff-sources
! grep -rnE "agent-browser|send_keys|\.click\(|Runtime\.evaluate|Input\.dispatch|DOM\.getDocument" agentic-research/lib agentic-research/scripts
! grep -rqiE "clawdbot|steinberger" agentic-research
test -f agentic-research/skills/evidence-first-research/references/apps.md
test -d agentic-research/evals/assisted-app-never-submits
test -d agentic-research/evals/papers-doi-conflict
test -d agentic-research/evals/web-research-owner-page
```

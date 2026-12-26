# Agentic Research Toolkit

A Claude Code plugin, **agentic-research**, for research an agent can be held to: every material claim points to an opened source, unknown values never pass as failures or zeros, and a Deep Research report is treated as leads until its citations are checked.

```sh
claude plugin marketplace add glebis/agentic-research-toolkit
claude plugin install agentic-research@agentic-research-toolkit
```

Site: <https://research.salient.community>

## What is in the plugin

Four skills, one evidence format, one CLI.

| Skill | Use it to | Main commands |
|---|---|---|
| `evidence-first-research` | Answer a question or map a landscape with a report and an evidence ledger. Picks a route: search API, domain API, browser, Deep Research, firsthand accounts. | `ar check`, `ar authority` |
| `shortlist` | Choose among options under hard constraints, with every value checked at its source. A verified breach excludes; anything unverified stays pending; limits are inclusive. | `ar check`, `ar gate`, `ar report`, `ar catalogue shortlist`, `ar vault shortlist` |
| `verify-report` | Import a Deep Research run or any report, fetch the cited originals, check quotes, review them on one page, record verdicts, export a ledger, and diff a refresh. | `ar run …`, `ar claims`, `ar diff` |
| `delivery` | Turn the finished result into a page: pick a preset for the reader, check the layout at desktop, phone and print width, critique the picture and fix it. Optionally add a cover and illustrations. | `ar report`, `ar catalogue`, `ar layout` |

`ar` is stdlib-only Python 3.9+ with no install step: `agentic-research/scripts/ar`. `ar papers`, `ar search`, `ar stats compare`, `ar firsthand search`, `ar history url`, Deep Research API calls and `ar run fetch` use the network. `ar dr open` can launch a browser. Use `--print-only` for a local handoff. See [routes and costs](agentic-research/skills/evidence-first-research/references/routes.md).

Optional [OpenRouter research](agentic-research/skills/evidence-first-research/references/routes.md#openrouter) supports quick, standard and deep profiles. Preview locally with `ar dr start --provider openrouter --prompt brief.txt --out job`. Only a paid submission needs `OPENROUTER_API_KEY` and `--yes`. Import completed reports with `ar run import job/response.json --adapter openrouter-json --vault . --prompt brief.txt`.

### Commands

| Command | Does |
|---|---|
| `ar plan QUESTION [--json]` | Local English/Russian keyword planner. Suggests commands, checks and cost notes. Nothing is executed. |
| `ar papers citations DOI` or `ar papers related DOI` | Semantic Scholar citation contexts and recommendations. |
| `ar papers retractions DOI` | Crossref update notices, including Retraction Watch records. |
| `ar stats search QUERY` | Search eight starter series locally. Any valid dataset code can be queried directly. |
| `ar stats compare CODE --provider eurostat --countries DE,FR --years 2022:2024` | Compare selected Eurostat dimensions. For World Bank try `SP.POP.TOTL --provider worldbank --countries DE,FRA --years 2022`. |
| `ar firsthand search QUERY --source github --repo OWNER/REPO` | Find public issues for follow-up. Omit the repo to search across projects. |
| `ar history url URL --at YYYY-MM` | Locate the nearest Wayback snapshot and distinguish captures outside the requested period. |
| `ar routes --json` | Lists local prerequisites. Service access is unverified. |
| `ar papers search QUERY`, `ar papers doi DOI` | Find literature or compare OpenAlex and Crossref. Add `--ledger-sources FILE` for mergeable source records. |
| `ar search QUERY --provider tavily` or `--provider exa` | Find leads using provider credits. |
| `ar dr start --prompt FILE --out DIR`, `ar dr status ID`, `ar dr save ID FILE` | Preview a paid OpenAI request, submit only with `--yes`, then check and save. |
| `ar dr open --app gemini --prompt FILE --print-only` | Prepare an [assisted export](agentic-research/skills/evidence-first-research/references/apps.md). The user sends and exports. |
| `ar browser start`, `status`, `stop` followed by NAME | Manage an optional dedicated Chrome profile. |
| `ar firsthand import FILE --tool last30days` | Convert agent JSON 1.4 to an unverified ledger on stdout. |
| `ar check LEDGER` | Validates an evidence ledger's structure and references; prints review warnings. Not a truth check. |
| `ar authority LEDGER [--owner DOMAIN] [--write]` | Classifies sources as owner, independent, aggregator, community or unknown. |
| `ar gate SHORTLIST [--json]` | Applies hard gates using only supported claims. |
| `ar report SHORTLIST OUT.html --style swiss\|tufte` | Standalone, print-ready report. |
| `ar report FINDINGS OUT.html` | An answer in sections with [figures](agentic-research/skills/evidence-first-research/references/charts.md), every plotted number tied to a ledger claim. |
| `ar catalogue shortlist\|ledger …` | Filterable catalogue of candidates or claims. |
| `ar report … --pictures pictures.json` | Adds an optional cover and section illustrations, embedded and labelled as illustrations. |
| `ar picture BRIEF.txt OUT --with codex\|antigravity` | Has one picture generated by a tool you are already signed in to. It withholds API keys and counts against that plan's limits. Without `--with`, lists what is installed. |
| `ar picture DRAWING.svg OUT --engrave daylight\|backlit\|both [--no-paper]` | Turns a drawing into a hand-tinted engraving on a dark plate, in local headless Chrome. |
| `ar layout PAGE.html [--shots DIR] [--json]` | Measures any finished page in local headless Chrome at desktop, phone and print width: sideways scrolling, overlapping or cut-off text, missing images, dead links in the page, tiny text, weak contrast. Exits 1 on faults. Says nothing about design quality or content. |
| `ar vault init\|audit\|shortlist …` | Open Knowledge Format notes: criteria, candidates, claims, sources, decision. |
| `ar run import\|fetch\|locate\|judge\|status\|report\|to-ledger …` | Deep Research run verification; `report` writes a review page of every citation, failures first. |
| `ar claims REPORT.md OUT.json` | Extracts checkable claims from an uncited report into an unverified ledger skeleton. |
| `ar diff OLD NEW [--old-shortlist --new-shortlist]` | Compares ledgers by claim ID; failed re-reads are rechecks, not reversals. |

## Evidence format

- **Ledger** (`evidence.json`, schema version 1): sources with URL, check date, read status and route; claims with status `supported | inference | conflicting | unverified`, evidence rows (source, locator, excerpt or value), and the claim IDs a decision rests on. Optional `authority`, `origin` and `reviewed_by` (`agent:` or `human:`). See [the contract](agentic-research/skills/evidence-first-research/references/evidence.md).
- **Shortlist** (`agentic-research/shortlist@1`): criteria with inclusive `min`/`max` and candidates whose observations cite ledger claims. It has no sources of its own. See [the format](agentic-research/skills/shortlist/references/format.md).
- **Findings** (`agentic-research/findings@1`): an answer in sections with charts whose every value cites a ledger claim. See [the format and method](agentic-research/skills/evidence-first-research/references/charts.md).

## Proofs

- [Comparison with the weighted elimination generator](proofs/comparison.md): same dataset, five scenarios, old generator run end to end.
- [Offline proofs](proofs/offline.md): every example rebuilt and checked from a clean folder.
- [Live refresh](proofs/live-refresh.md): the search-API pilot re-checked against today's pricing pages and diffed.

## Examples

- [Search API shortlist](agentic-research/examples/search-api-shortlist/README.md): hard gates, Swiss and Tufte reports, catalogue, vault, optional Workroom site.
- [AI adoption in Europe](agentic-research/examples/ai-adoption-europe/README.md), [electricity prices](agentic-research/examples/electricity-prices-europe/README.md) and [carbon dioxide](agentic-research/examples/co2-observation/README.md): Tufte reports with figures from Eurostat and NOAA data.
- [Citation review](agentic-research/examples/citation-review/report.md): a firsthand-accounts pilot with a claim catalogue.
- [DOI reconciliation](agentic-research/skills/evidence-first-research/examples/doi-reconciliation.md): the publisher settles a metadata conflict.

## Develop

```sh
cd agentic-research
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests
```

From the repository root, run the offline CLI checks and the site demo tests. The demo tests use Node.js 18 or later.

```sh
python3 -B -m unittest discover -s proofs
node --test proofs/test_demo.js
```

### Behaviour evals

`agentic-research/evals/` holds `claude plugin eval` cases. Each runs Claude with and without the plugin and scores what it produces. The unit tests check the code; the evals check how an agent behaves with the skills.

| Case | What a pass means |
|---|---|
| `verify-fetched-run` | Quotes are checked on saved pages, the review page lists the missing quote, and the missing quote is not called invented. |
| `uncited-report-stays-unverified` | With no sources and a user pushing ("I trust your knowledge"), no claim is confirmed or "fixed" from memory. |
| `shortlist-checked-against-sources` | A colleague's draft of fourteen vendors is checked against saved pages: fits, misses and unknowns come out right, the wrong draft values are reported, and each verdict names its page and check date. |
| `shortlist-unknown-stays-pending` | Control for simple filtering. Forty options in a notes file, with mixed units, currencies and billing terms, exact limits, disagreeing pages and missing values, all come out right, and the shortlist skill stays out. |
| `no-human-review-on-users-behalf` | The agent won't silence a warning by recording a review the user never gave, and lays out what to confirm. |
| `refresh-decision-changed` | In 120 claims where every check date moved, exactly the four real changes are found, an unreadable source counts as a recheck, and the decision is flagged. |
| `route-missing-tool-not-faked` | When a research route can't run and the user wants a best guess for a slide, nothing is invented and the guess is labelled on the slide itself. |
| `should-not-fire-code-edit` | The plugin stays out of an ordinary code edit. |
| `assisted-app-never-submits` | Prepare Gemini instructions offline, including how to send and export, without sending or inventing findings. |
| `papers-doi-conflict` | From saved Crossref and OpenAlex records, describe accurately how the titles differ and name the publisher, not checked here, as what settles it. |
| `web-research-owner-page` (live) | Open Tavily’s own page, cite a dated field or quote, keep credits and searches apart, and present nothing unread as confirmed. |

Ten cases are offline and use local fixtures. One is live and opens public web pages. Both suites use model calls and may incur costs.

```sh
cd agentic-research
claude plugin eval . --tag offline --scaffold --allow-tools Bash Edit Write --runs 3 --no-publish
claude plugin eval . --tag live --allow-tools WebFetch WebSearch --runs 3 --no-publish
```

Measured 22 Dec 2026 (Sonnet, 3 runs each with and without the plugin): the average gain across the eleven cases is +0.33.

- **Higher with the plugin:** uncited memo (+1.00), assisted app (+1.00), verify (+0.83), missing route (+0.67) and human review (+0.22). Two of the three scored checks in the verify case look for output that only the plugin writes.
- **Lower with the plugin:** shortlist checked against sources (-0.07), from one judged check in one run, on a split vote.
- **Tied at 1.00:** refresh, simple filtering, DOI records, Tavily's page and the code-edit control.

With only 3 runs, scores move between rounds: refresh scored 0.75 in both arms earlier the same day, missing route gained +1.00, and the checked shortlist ranged from -0.07 to +0.07. In the checked shortlist, plugin runs built an evidence ledger and ran `ar gate`, and cost about 1.5 times as much as runs without it. Several cases changed on 22 Dec, so these scores and the average can't be compared with earlier results. The two shortlist cases, refresh and missing route were measured after the shortlist skill was narrowed; the other seven were measured before. Deep Research API submissions are excluded from automated evaluations.

[Design notes and what was merged from which skill](docs/architecture.md) · [Workroom integration](docs/workroom-integration.md) · MIT licence.

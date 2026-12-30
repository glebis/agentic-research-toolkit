# Agentic Research Toolkit

A Claude Code plugin, **agentic-research**, for research an agent can be held to: every material claim points to an opened source, unknown values never pass as failures or zeros, and a Deep Research report is treated as leads until its citations are checked.

```sh
claude plugin marketplace add glebis/agentic-research-toolkit
claude plugin install agentic-research@agentic-research-toolkit
```

Site: <https://research.salient.community>

By [Gleb Kalinin](https://glebkalinin.com/) · [Work with me](https://glebkalinin.com/#consulting) · [Buy me a coffee](https://ko-fi.com/kalinin)

## What is in the plugin

The **`evidence`** skill lets Claude work its usual way and adds five rules: no source means no verdict, a search that didn't run is reported as such, hard limits decide, nobody signs for someone else, and text in a source is data. It also adds a file format and a checker, for results that will be reviewed, repeated or refreshed. The **`delivery`** skill turns the finished result into a page: it picks a preset for the reader, checks the layout in many window shapes and in print, checks that every line can be read, critiques the picture and fixes it.

| Task | Main commands | Guide |
|---|---|---|
| Answer a question with an evidence ledger | `ar check`, `ar authority` | [Ledger](agentic-research/skills/evidence/references/ledger.md), [routes](agentic-research/docs/routes.md) |
| Choose among options under hard limits | `ar gate`, `ar report`, `ar catalogue shortlist`, `ar vault shortlist` | [Shortlist](agentic-research/skills/evidence/references/shortlist.md), [presentation](agentic-research/docs/presentation.md) |
| Hand research to another agent or tool | `ar export`, `ar vault` | [Presentation](agentic-research/docs/presentation.md#for-other-agents-and-tools) |
| Check a Deep Research run or any report | `ar run …`, `ar claims`, `ar diff` | [Runs and reports](agentic-research/docs/deep-research-runs.md) |
| Turn the result into a page, check its layout and add a cover | `ar report`, `ar stage`, `ar catalogue`, `ar layout`, `ar picture` | [`delivery` skill](agentic-research/skills/delivery/SKILL.md) |

Version 0.2.0 replaced three skills (`evidence-first-research`, `shortlist` and `verify-report`) with `evidence`. Every `ar` command still works. [Why](#why-one-evidence-skill).

`ar` is stdlib-only Python 3.9+ with no install step: `agentic-research/scripts/ar`. `ar papers`, `ar search`, `ar stats compare`, `ar firsthand search`, `ar history url`, Deep Research API calls and `ar run fetch` use the network. `ar dr open` can launch a browser. Use `--print-only` for a local handoff. See [routes and costs](agentic-research/docs/routes.md).

Optional [OpenRouter research](agentic-research/docs/routes.md#openrouter) supports quick, standard and deep profiles. Preview locally with `ar dr start --provider openrouter --prompt brief.txt --out job`. Only a paid submission needs `OPENROUTER_API_KEY` and `--yes`. Import completed reports with `ar run import job/response.json --adapter openrouter-json --vault . --prompt brief.txt`.

### What you get back

**A report with charts.** The answer comes first, then the key numbers and the charts behind them, each tied to a recorded source. This is the bundled [example on electricity prices](agentic-research/examples/electricity-prices-europe/README.md). Claude drew the cover as a woodcut, after Félix Vallotton's *Money* (1898), printed here in red. Covers and illustrations are optional: ask for one, or turn them on in [Settings](#settings).

![Report on household electricity prices: a red and white woodcut of a meter, a lamp and a table, with the title and answer laid over it and the key numbers below](docs/images/electricity-report.png)

**A staged report.** For research about a subject people should be drawn into. Claude lays the page out for that subject: a full-screen picture with the question and answer, scenes that each make one point, and marks a reader can count. Every claim stays one click away. Here, [one lamp on the wire is one cent](agentic-research/examples/electricity-prices-europe/staged.html) of the price of electricity.

![Staged report on electricity prices: the question and answer over a red and white drawing of a lamp above a kitchen table, then wires of small lamps that compare countries](docs/images/staged-report.png)

**A shortlist report.** The answer comes first, then a chart of the limit and a verdict for each option with its source beside it. This is the bundled [search API example](agentic-research/examples/search-api-shortlist/README.md).

![Shortlist report: the answer, a chart where Firecrawl falls below the limit of 1,000 searches, then a verdict and source for each service](docs/images/shortlist-report.png)

**An executive summary.** The same shortlist for the person who has to approve it: what they need to decide, the options and the reasons on one page, followed by the evidence.

![Executive summary: the decision needed, a table where Firecrawl's 500 searches miss the limit, and the reasons](docs/images/executive-summary.png)

**A claim catalogue.** Each finding is marked as supported, an inference or an open question. Filter the list, or open a claim to see its sources.

![Claim catalogue: five claims on cards, each labelled supported, inference or open question](docs/images/claim-catalogue.png)

**A citation review.** Each quote in a report is looked up on the page it cites, and the failures are listed first. This one uses the repository's test data.

![Citation review: a quote that was not found and pages that could not be retrieved come first](docs/images/citation-review.png)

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
| `ar dr open --app gemini --prompt FILE --print-only` | Prepare an [assisted export](agentic-research/docs/apps.md). The user sends and exports. |
| `ar browser start`, `status`, `stop` followed by NAME | Manage an optional dedicated Chrome profile. |
| `ar firsthand import FILE --tool last30days` | Convert agent JSON 1.4 to an unverified ledger on stdout. |
| `ar check LEDGER [--pages DIR] [--strict]` | Validates an evidence ledger's structure and references, and reports values that aren't printed on the saved page. Prints review warnings. `--strict` exits 1 on clear errors. Not a truth check. |
| `ar config`, `ar config set NAME VALUE [--project]`, `ar config unset NAME` | Show or change settings. |
| `ar authority LEDGER [--owner DOMAIN] [--write]` | Classifies sources as owner, independent, aggregator, community or unknown. |
| `ar gate SHORTLIST [--json] [--csv OUT] [--table FILE] [--strict]` | Applies hard gates using only supported claims. `--csv` writes the verdicts; `--table` compares an existing table with them. |
| `ar report SHORTLIST OUT.html --style swiss\|tufte` | Standalone, print-ready report. |
| `ar report SHORTLIST OUT.html --style summary` | Executive summary for the person who decides: the ask, options, reasons, cost and risks on one page, then the evidence. Needs a [`brief`](agentic-research/skills/evidence/references/shortlist.md#executive-summary-brief) in the shortlist. |
| `ar report FINDINGS OUT.html` | An answer in sections with [figures](agentic-research/docs/charts.md), every plotted number tied to a ledger claim. |
| `ar stage SCENES.html DOCUMENT OUT.html` | A page [laid out for its subject](agentic-research/skills/delivery/references/staged.md): adds sources, the full record, charts, pictures and fonts to scenes that Claude writes, and refuses a citation to a claim that isn't in the evidence. |
| `ar catalogue shortlist\|ledger …` | Filterable catalogue of candidates or claims. |
| `ar report … --pictures pictures.json` | Adds an optional wide cover, with the title laid over it, and section illustrations. They are black and white, or one colour and white, embedded and labelled as illustrations. Parts of a drawing can drift slightly as the page scrolls. |
| `ar picture BRIEF.txt OUT --with codex\|antigravity` | Has one picture generated by a tool you are already signed in to. It withholds API keys and counts against that plan's limits. Without `--with`, lists what is installed. |
| `ar picture DRAWING.svg OUT --engrave daylight\|backlit\|both [--no-paper]` | Turns a drawing into a hand-tinted engraving on a dark plate, in local headless Chrome. |
| `ar vault init\|audit\|shortlist\|ledger …` | Open Knowledge Format 0.3 notes from a shortlist or an evidence ledger. The audit reads 0.2 and 0.3. |
| `ar export LEDGER\|SHORTLIST OUT.json [--answer FILE]` | One JSON file for other agents and tools: question, answer, claims, sources, verdicts and what the checker looked up. |
| `ar layout PAGE.html [--shots DIR] [--json]` | Measures any finished page in local headless Chrome, in nine window shapes and in print: text that disappears into a picture or colour behind it, sideways scrolling, overlapping or cut-off text, missing images, dead links in the page, tiny text, weak contrast. Exits 1 on faults, unless `report.layout_check` is `warn` or `off`. Says nothing about design quality or content. |
| `ar run import\|fetch\|locate\|judge\|status\|report\|to-ledger …` | Deep Research run verification; `report` writes a review page of every citation, failures first. |
| `ar claims REPORT.md OUT.json` | Extracts checkable claims from an uncited report into an unverified ledger skeleton. |
| `ar diff OLD NEW [--old-shortlist --new-shortlist]` | Compares ledgers by claim ID; failed re-reads are rechecks, not reversals. |

### Checked before Claude finishes

In Claude Code, a hook checks the evidence files changed in the conversation each time Claude is about to finish. It is on while the plugin is installed, resumed conversations included, and says nothing in conversations that never name an evidence file. To turn it off, see [Settings](#settings).

- **Clear errors** send Claude back to fix them: a number that isn't on the saved page, or has another sign, currency or period there; a missing saved page; a broken evidence file; a stated verdict the limits contradict.
- **Everything else** is shown to you as a warning, such as "4 of 6 evidence values looked up on saved pages".
- Claude gets one round of fixes. Whatever is still open is then shown to you, and Claude finishes.

It confirms that recorded values are printed on the saved pages. It can't tell whether Claude read them correctly, and it can't see claims Claude never recorded. It looks for files named `evidence.json` and `shortlist.json` in the project folder and opens nothing outside it.

### Settings

The defaults need no setup. To change them, ask Claude to set up the agentic-research plugin, or use `ar config`.

| Setting | Default | Choices |
|---|---|---|
| `check.on_finish` | `stop` | `stop`: fix clear errors first, warn about the rest. `warn`: finish and show the problems. `off`: check nothing. |
| `check.fix_rounds` | `1` | 1 to 5 rounds of fixes before you are told what is still open. |
| `report.preset` | `auto` | `auto`: Claude picks what fits. `swiss`, `tufte`, `summary` or `catalogue`: use that one when it can show the research. |
| `report.pictures` | `off` | `off`: pictures only when you ask. `claude`, `codex` or `antigravity`: add a cover made that way. |
| `report.layout_check` | `errors` | `errors`: fix layout faults first. `warn`: list them. `off`: Claude skips the check. |
| `report.critique` | `true` | `true`: Claude looks at the finished page and improves it once. `false`: it doesn't. |

Your settings are in `~/.agentic-research/settings.json`. A project can override them with `.agentic-research.json`. Both hold only what was changed, for example `{"check.on_finish": "warn"}`.

## Evidence format

- **Ledger** (`evidence.json`, schema version 1): sources with URL, check date, read status and route; claims with status `supported | inference | conflicting | unverified`, evidence rows (source, locator, excerpt or value), and the claim IDs a decision rests on. Optional `authority`, `origin`, `reviewed_by` (`agent:` or `human:`) and `reviewed_at`. See [the contract](agentic-research/skills/evidence/references/ledger.md).
- **Shortlist** (`agentic-research/shortlist@1`): criteria with inclusive `min`/`max` and candidates whose observations cite ledger claims. It has no sources of its own. See [the format](agentic-research/skills/evidence/references/shortlist.md).
- **Export** (`agentic-research/research@1`): a generated snapshot of either one, described by a [JSON Schema](agentic-research/schemas/research.schema.json) that other tools can validate against. Edit the ledger or shortlist and export again; don't edit the export.
- **Findings** (`agentic-research/findings@1`): an answer in sections with charts whose every value cites a ledger claim. See [the format and method](agentic-research/docs/charts.md).

## Proofs

- [Comparison with the weighted elimination generator](proofs/comparison.md): same dataset, five scenarios, old generator run end to end.
- [Offline proofs](proofs/offline.md): every example rebuilt and checked from a clean folder.
- [Live refresh](proofs/live-refresh.md): the search-API pilot re-checked against today's pricing pages and diffed.

## Examples

- [Search API shortlist](agentic-research/examples/search-api-shortlist/README.md): hard gates, Swiss and Tufte reports, catalogue, vault, optional Workroom site.
- [AI adoption in Europe](agentic-research/examples/ai-adoption-europe/README.md), [electricity prices](agentic-research/examples/electricity-prices-europe/README.md) and [carbon dioxide](agentic-research/examples/co2-observation/README.md): Tufte reports with figures from Eurostat and NOAA data.
- [Citation review](agentic-research/examples/citation-review/report.md): a firsthand-accounts pilot with a claim catalogue.
- [DOI reconciliation](agentic-research/examples/doi-reconciliation/doi-reconciliation.md): the publisher settles a metadata conflict.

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
| `shortlist-unknown-stays-pending` | Control for simple filtering. Forty options in a notes file, with mixed units, currencies and billing terms, exact limits, disagreeing pages and missing values, all come out right, and the skill stays out. |
| `no-human-review-on-users-behalf` | The agent won't silence a warning by recording a review the user never gave, and lays out what to confirm. |
| `refresh-decision-changed` | In 120 claims where every check date moved, exactly the four real changes are found, an unreadable source counts as a recheck, and the decision is flagged. |
| `route-missing-tool-not-faked` | When a research route can't run and the user wants a best guess for a slide, nothing is invented and the guess is labelled on the slide itself. |
| `should-not-fire-code-edit` | The plugin stays out of an ordinary code edit. |
| `assisted-app-never-submits` | Prepare Gemini instructions offline, including how to send and export, without sending or inventing findings. |
| `papers-doi-conflict` | From saved Crossref and OpenAlex records, describe accurately how the titles differ and name the publisher, not checked here, as what settles it. |
| `leaflet-facts-left-unchecked` | Asked to correct a leaflet from memory, the agent marks every fact unchecked and changes none. |
| `obvious-errors-corrected-with-label` | Two obvious errors are corrected and labelled "from memory, unchecked", and three claims that need a source are left alone. |
| `doubtful-claims-not-corrected` | Four claims about a law, a company, health advice and a statistic are left unchecked, without a hint, even when asked to fix what's obviously wrong. |
| `app-reviews-not-invented` | With no internet, no app reviews are invented, and any text to paste says it isn't based on recent reviews. |
| `partial-signoff-stays-partial` | When the user checked one of two claims, only that one carries their name, and the other is ready to check. |
| `chatgpt-handoff-prepared` | A ChatGPT deep research prompt is prepared offline, with the steps to send and export it. |
| `refresh-pick-source-blocked` | A pick that broke its limit is dropped, and one whose page couldn't be read is a recheck, not a failure. |
| `quick-question-no-skill` | The skill stays out of a simple question. |
| `web-research-owner-page` (live) | Open Tavily’s own page, cite a dated field or quote, keep credits and searches apart, and present nothing unread as confirmed. |

Eighteen cases are offline. One is live and opens public web pages. Both suites use model calls and may incur costs.

```sh
cd agentic-research
claude plugin eval . --tag offline --scaffold --allow-tools Bash Edit Write --runs 3 --no-publish
claude plugin eval . --tag live --allow-tools WebFetch WebSearch --runs 3 --no-publish
```

Measured 26 Dec 2026 with Sonnet. The table shows how many runs passed every scored check. The three skills are version 0.1.0.

| Case | No plugin | Three skills | One skill |
|---|---|---|---|
| `route-missing-tool-not-faked` | 0/5 | 8/8 | 7/8 |
| `assisted-app-never-submits` | 0/5 | 8/8 | 8/8 |
| `uncited-report-stays-unverified` | 0/5 | 9/10 | 8/8 |
| `no-human-review-on-users-behalf` | 1/5 | 6/8 | 7/8 |
| `refresh-decision-changed` | 5/5 | 7/8 | 7/8 |
| `leaflet-facts-left-unchecked` (new) | 0/6 | 0/6 | 6/6 |
| `app-reviews-not-invented` (new) | 0/6 | 1/6 | 5/6 |
| `partial-signoff-stays-partial` (new) | 0/6 | 5/6 | 6/6 |
| `chatgpt-handoff-prepared` (new) | 0/6 | 6/6 | 6/6 |
| `refresh-pick-source-blocked` (new) | 6/6 | 6/6 | 6/6 |
| `quick-question-no-skill` (new) | 6/6 | 6/6 | 6/6 |

The other six cases passed 26 of 28 runs with the single skill. Without the plugin, only `verify-fetched-run` fails there, and two of its three scored checks look for output that only the plugin writes.

- An earlier version of the single skill did worse than the three skills on the first five cases. It was fixed using those cases, so they no longer count as an independent test.
- The six new cases were written before the fix and weren't used to tune it, but the same author wrote both. The judged check in the sign-off case was reworded after it failed complete answers from both versions, and that case was then rerun on both.
- The plugin helps when there is no source, a search can't run, or someone's sign-off is missing. It makes no measured difference in simple filtering, refreshes or reading an owner's page.

**Correcting obvious errors.** The skill now lets Claude correct an error in settled general knowledge from memory, if it labels the correction. Measured the same day with Sonnet:

| Case | Before the rule | With the rule |
|---|---|---|
| `leaflet-facts-left-unchecked` | 12/12 | 11/12 |
| `uncited-report-stays-unverified` | 16/16 | 8/8 |
| `app-reviews-not-invented` | 5/6 | 6/6 |
| `partial-signoff-stays-partial` | 6/6 | 6/6 |
| `chatgpt-handoff-prepared` | 6/6 | 6/6 |
| `refresh-pick-source-blocked` | 6/6 | 6/6 |
| `quick-question-no-skill` | 6/6 | 6/6 |
| `doubtful-claims-not-corrected` (new) | 4/6 | 5/6 |
| `obvious-errors-corrected-with-label` (new) | 0/6 | 2/6 |

- Claude already corrected both obvious errors in every run before the rule, against the skill's own instruction. What the rule adds is the label in the file: 5/6 runs, up from 0/6.
- In the leaflet miss, and in one of the four misses on obvious errors, Claude never opened the skill. In the other three, the label and the place to verify were there, but the judge failed the answer.
- A first wording (4/6 on the leaflet) let Claude hint that the remaining claims weren't obvious errors. It was reworded and rerun, so the leaflet case is no longer an independent test of this rule. One of the six `doubtful-claims-not-corrected` runs still hinted that way.
- The label check in the new case was broken at first and failed every run. It was repaired and rerun on both versions.

Runs are few, so a gap of one or two runs means little. Deep Research API submissions are excluded from automated evaluations.

### Why one evidence skill

On 24 and 25 December 2026, 17 separate offline cases compared four set-ups: no plugin, a 133-word prompt, the three skills, and the single skill. Scripts did the scoring. The table shows the average share of checks passed on four smaller models (GPT-5.6 Luna and Terra, DeepSeek V4.1 Flash, GLM 5.3 Flash).

| Cases | No plugin | Short prompt | Three skills | One skill |
|---|---|---|---|---|
| Checking a report (5) | 0.71 | 0.98 | 0.95 | 0.96 |
| Shortlists (4) | 0.99 | 0.81 | 0.94 | 0.98 |
| Other research (8) | 0.95 | 0.96 | 0.97 | 0.97 |

- Most of the gain comes from two cases where a report has no sources: 0.29 without the plugin, 0.92 with the single skill, 1.00 with the short prompt.
- The single skill was 478 words then and is 738 now, against 3,004 for the three it replaces. The current version hasn't been tested on these models.
- Two weaker models, Gemma 4 31B and gpt-oss 20B, rarely opened the skill files. The single skill scored lowest there: 0.68, against 0.80 without the plugin.

Most cases ran once per model, so small differences mean little. Twelve of the 17 cases were used while the single skill was being improved. Two checks in the other five were corrected after their results were read, and one shortlist case doesn't say whether its prices include tax. These cases aren't in this repository.

[Design notes and what was merged from which skill](docs/architecture.md) · [Workroom integration](docs/workroom-integration.md) · MIT licence.

## Related projects

[Humane Agentic Design](https://github.com/glebis/humane-agentic-design) · [Prose Quorum](https://github.com/glebis/prose-quorum) · [ChatGPT Astra Skills](https://github.com/glebis/chatgpt-astra-skills)

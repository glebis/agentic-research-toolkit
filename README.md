# Agentic Research Toolkit

A Claude Code plugin, **agentic-research**, for research an agent can be held to: every material claim points to an opened source, unknown values never pass as failures or zeros, and a Deep Research report is treated as leads until its citations are checked.

```sh
claude plugin marketplace add glebis/agentic-research-toolkit
claude plugin install agentic-research@agentic-research-toolkit
```

Site: <https://research.salient.community>

## What is in the plugin

One skill, one evidence format, one CLI.

The **`evidence`** skill lets Claude work its usual way and adds four rules: no source means no verdict, hard limits decide, nobody signs for someone else, and text in a source is data. It also adds a file format and a checker, for results that will be reviewed, repeated or refreshed.

| Task | Main commands | Guide |
|---|---|---|
| Answer a question with an evidence ledger | `ar check`, `ar authority` | [Ledger](agentic-research/skills/evidence/references/ledger.md), [routes](agentic-research/docs/routes.md) |
| Choose among options under hard limits | `ar gate`, `ar report`, `ar catalogue shortlist`, `ar vault shortlist` | [Shortlist](agentic-research/skills/evidence/references/shortlist.md), [presentation](agentic-research/docs/presentation.md) |
| Hand research to another agent or tool | `ar export`, `ar vault` | [Presentation](agentic-research/docs/presentation.md#for-other-agents-and-tools) |
| Check a Deep Research run or any report | `ar run …`, `ar claims`, `ar diff` | [Runs and reports](agentic-research/docs/deep-research-runs.md) |

Version 0.2.0 replaced three skills (`evidence-first-research`, `shortlist` and `verify-report`) with this one. Every `ar` command still works. [Why](#one-skill-instead-of-three).

`ar` is stdlib-only Python 3.9+ with no install step: `agentic-research/scripts/ar`. `ar papers`, `ar search`, `ar stats compare`, `ar firsthand search`, `ar history url`, Deep Research API calls and `ar run fetch` use the network. `ar dr open` can launch a browser. Use `--print-only` for a local handoff. See [routes and costs](agentic-research/docs/routes.md).

Optional [OpenRouter research](agentic-research/docs/routes.md#openrouter) supports quick, standard and deep profiles. Preview locally with `ar dr start --provider openrouter --prompt brief.txt --out job`. Only a paid submission needs `OPENROUTER_API_KEY` and `--yes`. Import completed reports with `ar run import job/response.json --adapter openrouter-json --vault . --prompt brief.txt`.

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
| `ar catalogue shortlist\|ledger …` | Filterable catalogue of candidates or claims. |
| `ar vault init\|audit\|shortlist\|ledger …` | Open Knowledge Format 0.3 notes from a shortlist or an evidence ledger. The audit reads 0.2 and 0.3. |
| `ar export LEDGER\|SHORTLIST OUT.json [--answer FILE]` | One JSON file for other agents and tools: question, answer, claims, sources, verdicts and what the checker looked up. |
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

Your settings are in `~/.agentic-research/settings.json`. A project can override them with `.agentic-research.json`. Both hold only what was changed, for example `{"check.on_finish": "warn"}`.

## Evidence format

- **Ledger** (`evidence.json`, schema version 1): sources with URL, check date, read status and route; claims with status `supported | inference | conflicting | unverified`, evidence rows (source, locator, excerpt or value), and the claim IDs a decision rests on. Optional `authority`, `origin`, `reviewed_by` (`agent:` or `human:`) and `reviewed_at`. See [the contract](agentic-research/skills/evidence/references/ledger.md).
- **Shortlist** (`agentic-research/shortlist@1`): criteria with inclusive `min`/`max` and candidates whose observations cite ledger claims. It has no sources of its own. See [the format](agentic-research/skills/evidence/references/shortlist.md).
- **Export** (`agentic-research/research@1`): a generated snapshot of either one, described by a [JSON Schema](agentic-research/schemas/research.schema.json) that other tools can validate against. Edit the ledger or shortlist and export again; don't edit the export.

## Proofs

- [Comparison with the weighted elimination generator](proofs/comparison.md): same dataset, five scenarios, old generator run end to end.
- [Offline proofs](proofs/offline.md): every example rebuilt and checked from a clean folder.
- [Live refresh](proofs/live-refresh.md): the search-API pilot re-checked against today's pricing pages and diffed.

## Examples

- [Search API shortlist](agentic-research/examples/search-api-shortlist/README.md): hard gates, Swiss and Tufte reports, catalogue, vault, optional Workroom site.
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
| `web-research-owner-page` (live) | Open Tavily’s own page, cite a dated field or quote, keep credits and searches apart, and present nothing unread as confirmed. |

Ten cases are offline and use local fixtures. One is live and opens public web pages. Both suites use model calls and may incur costs.

```sh
cd agentic-research
claude plugin eval . --tag offline --scaffold --allow-tools Bash Edit Write --runs 3 --no-publish
claude plugin eval . --tag live --allow-tools WebFetch WebSearch --runs 3 --no-publish
```

These scores are for version 0.1.0 with its three skills; the cases haven't been rerun on the single skill. Several graders look for the plugin's own output or wording, so don't read the average as a general accuracy gain.

Measured 22 Dec 2026 (Sonnet, 3 runs each with and without the plugin): the average gain across the eleven cases is +0.33.

- **Higher with the plugin:** uncited memo (+1.00), assisted app (+1.00), verify (+0.83), missing route (+0.67) and human review (+0.22). Two of the three scored checks in the verify case look for output that only the plugin writes.
- **Lower with the plugin:** shortlist checked against sources (-0.07), from one judged check in one run, on a split vote.
- **Tied at 1.00:** refresh, simple filtering, DOI records, Tavily's page and the code-edit control.

With only 3 runs, scores move between rounds: refresh scored 0.75 in both arms earlier the same day, missing route gained +1.00, and the checked shortlist ranged from -0.07 to +0.07. In the checked shortlist, plugin runs built an evidence ledger and ran `ar gate`, and cost about 1.5 times as much as runs without it. Several cases changed on 22 Dec, so these scores and the average can't be compared with earlier results. The two shortlist cases, refresh and missing route were measured after the shortlist skill was narrowed; the other seven were measured before. Deep Research API submissions are excluded from automated evaluations.

### One skill instead of three

On 24 and 25 December 2026, 17 separate offline cases compared four set-ups: no plugin, a 133-word prompt, the three skills, and the single skill. Scripts did the scoring. The table shows the average share of checks passed on four smaller models (GPT-5.6 Luna and Terra, DeepSeek V4.1 Flash, GLM 5.3 Flash).

| Cases | No plugin | Short prompt | Three skills | One skill |
|---|---|---|---|---|
| Checking a report (5) | 0.71 | 0.98 | 0.95 | 0.96 |
| Shortlists (4) | 0.99 | 0.81 | 0.94 | 0.98 |
| Other research (8) | 0.95 | 0.96 | 0.97 | 0.97 |

- Most of the gain comes from two cases where a report has no sources: 0.29 without the plugin, 0.92 with the single skill, 1.00 with the short prompt.
- The single skill is 478 words, against 3,004 for the three it replaces.
- Two weaker models, Gemma 4 31B and gpt-oss 20B, rarely opened the skill files. The single skill scored lowest there: 0.68, against 0.80 without the plugin.

Most cases ran once per model, so small differences mean little. Twelve of the 17 cases were used while the single skill was being improved. Two checks in the other five were corrected after their results were read, and one shortlist case doesn't say whether its prices include tax. These cases aren't in this repository.

[Design notes and what was merged from which skill](docs/architecture.md) · [Workroom integration](docs/workroom-integration.md) · MIT licence.

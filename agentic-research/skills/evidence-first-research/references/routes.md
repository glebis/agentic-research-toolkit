# Route selection

Run `ar routes --json` first. Select a route appropriate to the question and available budget. Record actual access failures. All snippets, metadata matches and imported posts begin as leads.

| Need | Route | Cost | Verify |
|---|---|---|---|
| Find owner pages | WebSearch and WebFetch or `ar search QUERY --provider tavily` / `--provider exa` | Claude allowance or provider credits | Read the original page. Never cite the snippet alone. |
| Read cited pages | `ar run fetch RUN` with Firecrawl | About one credit per page | Capture a quote and locator. |
| Citation trails | `ar papers citations DOI` or `ar papers related DOI` | Semantic Scholar public quota | Read the citing paper. A citation can disagree. |
| Publication status | `ar papers retractions DOI` | Crossref public quota | Review [update types and sources](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/). A missing notice is inconclusive. |
| European statistics | `ar stats compare isoc_eb_ai --countries EU27_2020 --filter indic_is=E_AI_TANY --filter size_emp=GE10 --filter unit=PC_ENT --years 2021:2025` | Public | Match sector, enterprise size, years, denominator and flags. Compare annualised changes for uneven intervals. |
| International indicators | `ar stats compare SP.POP.TOTL --provider worldbank --countries DE,FRA --years 2022` | Public, one call per geography | Match units and years. Inspect partial results and missing countries. |
| Public issue reports | `ar firsthand search "export failed" --source github --rows 5` | Public quota | Check issue timeline and maintainer response. Avoid claims about prevalence. |
| Earlier pages | `ar history url https://example.org/ --at 2024-01` | Public quota | Send only public URLs. Inspect the captured page and record actual timestamp. |
| Find papers | `ar papers search QUERY --from-year 2020 --rows 10` | OpenAlex public limits | Check the record and publication. |
| Reconcile metadata | `ar papers doi DOI --ledger-sources sources.json` | OpenAlex and Crossref public limits | Compare both records. The publisher settles conflicts. Merge the source array and add claims with exact field locators before `ar check`. |
| Optional OpenRouter investigation | `ar dr start --provider openrouter --profile standard --prompt brief.txt --out job` | Preview free, inference and searches billed on submission | [Profiles and import](#openrouter). Check the originals. |
| Broad investigation | `ar dr start --prompt brief.txt --out job`, then add `--yes` only with approval | Preview free, API submission billed | Use `ar dr status ID`, `ar dr save ID result.json`, then `ar run import result.json --vault . --adapter openai-json --prompt brief.txt`. Verify cited originals. |
| ChatGPT, Gemini, Claude or Perplexity | [Assisted export](apps.md) via `ar dr open` | User subscription | User sends and exports. Check links after import. |
| Firsthand reports | `ar firsthand import posts.json --tool last30days > leads.json` | Import free, upstream varies | Use the [agent JSON 1.4 export](https://github.com/mvanhorn/last30days-skill/blob/main/docs/reference/json-export.md). Open the original and verify the date and author before using it. |

Set TAVILY_API_KEY, EXA_API_KEY or OPENAI_API_KEY only for the chosen provider. AR_CONTACT_EMAIL optionally supplies a Crossref contact. DEEP_RESEARCH_MODEL overrides the default model. Never retry a failed paid submission without checking the provider for a recorded job.

An extraction API such as Firecrawl is another way to read a URL, not another source: give the extraction the same `origin` as the page. If an extraction misses a crucial footnote, inspect the original. Do not send private briefs or material to services outside the permission given for the task.

For a comparison, freeze the same brief, evidence criteria, time budget, and maximum open sources before running either path. Judge supported claims, false confidence, coverage gaps, elapsed time and known cost. Mark unfinished or blocked routes explicitly; do not turn missing data into a zero score.


## Planning and provenance

`ar plan "Is enterprise AI adoption accelerating in Europe?"` uses local rules and sends nothing. Dates, geography and the proposed measure are starting assumptions. Replace placeholders before use. For graphics, review supplied material, then look for references across media. Record inspection, source and reuse rights separately. Image search remains manual.

`ar stats search` checks a small local catalogue. Use [Eurostat](https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-getting-started/api) or [World Bank](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation) for other codes. Limit requests to 20 geographies and 100 years. Narrow Eurostat results to 10,000 cells with repeated `--filter DIMENSION=VALUE` options. Keep missing values distinct from zero. For each claim copy the returned endpoint, check date, field and exact dimensions into the ledger. For GitHub, archives and citations, open the original before recording evidence.

## OpenRouter

OpenAI remains the default. Preview with the command above. It reads a local prompt and needs no key. For an approved paid run, set `OPENROUTER_API_KEY`, choose a fresh output directory and append `--yes`. The prompt goes to OpenRouter and a model provider. Search queries may reach other services. Remove private details first.

| Profile | Model | Search |
|---|---|---|
| quick | google/gemini-3.1-flash-lite | Parallel Fast, up to two searches |
| standard (default) | google/gemini-3.1-flash-lite | Exa auto, up to five searches |
| deep | perplexity/sonar-deep-research | Sonar controls its own searches and costs |

The first two profiles allow up to five results per search. Models can skip search. These limits do not cap total spending. See [server tools](https://openrouter.ai/docs/guides/features/server-tools/web-search) and [Sonar pricing](https://openrouter.ai/perplexity/sonar-deep-research).

This is a synchronous [Responses API](https://openrouter.ai/docs/api_reference/responses/web-search) request. Keep `request.json`, `response.json` and `execution.json` together. Missing cost or engine observations are unknown. On timeout, check provider activity before submitting again. There is no automatic retry. The status and save commands are for direct OpenAI jobs.

Import a completed response with `ar run import job/response.json --adapter openrouter-json --vault . --prompt brief.txt`. Review the citations and use the normal fetch, locate, judge and export steps. A consulted URL alone establishes no claim. If spans are missing, inspect the report and use `ar claims` for an unverified skeleton.

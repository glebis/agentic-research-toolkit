# Plan: research routes inside the toolkit

6 December 2026 · Agreed scope

## Goal

The toolkit becomes the starting point for someone getting into agentic research. It **runs** research as well as checking it: web search, academic papers, Deep Research through the API, and Deep Research through the subscription apps (ChatGPT / GPT Pro, Gemini, Claude, Perplexity) in an assisted mode. Every route ends in the same place: sources opened, quotes located, unknowns pending, and an evidence record.

## Decisions (6 Dec 2026)

- **Assisted, not automated, for subscription apps.** Unattended submit-and-scrape breaks OpenAI's, Google's and Anthropic's consumer terms. The toolkit writes the prompt and opens the app with it ready (`?q=` prefill where the app supports it, clipboard otherwise). The user presses send and exports with the app's own export. The toolkit then imports and checks the result. No typing into or reading from the provider's page.
- **Bundle your own skills, depend on others'.**
  - Bundle: deep-research (rewritten stdlib-only on the Responses API) and browser-mate (dedicated browser profile).
  - Port cleanly: the Tavily client, and the useful parts of research-orchestrator. Never copy their folders, which hold personal notes.
  - Detect and offer to install: last30days (mvanhorn, MIT) and Firecrawl's search and papers skills (ISC).
- **Core stays stdlib-only.** No pip install. API keys are read from the environment and never printed.

## Phases

| # | What | Deliverable | Network in tests |
|---|---|---|---|
| 1 | **Availability check** | `ar routes`: each route ready / needs key / not installed, and how to enable it. Built-in web search, OpenAlex, Crossref, Firecrawl, Tavily, Exa, OpenAI Deep Research, the subscription apps, last30days | none (env and paths faked) |
| 2 | **Papers** | `ar papers search/doi` on OpenAlex + Crossref; results as ledger sources with the API field as the locator | fixture JSON |
| 3 | **Web search API** | `ar search` for Tavily and Exa (stdlib); snippets are leads, never evidence | fixture JSON |
| 4 | **Deep Research API** | `ar dr start/status/save` on the Responses API in background mode; output feeds `ar run import --adapter openai-json` | fixture JSON |
| 5 | **Assisted Deep Research in apps** | `ar dr open --app chatgpt|gemini|claude|perplexity`: writes the prompt file, prefills or copies it, opens the app; skill steps for exporting with links (Gemini: Export to Docs → Download Markdown) and importing | none |
| 6 | **Firsthand accounts** | last30days detection and an import of its results as sources with dates; posts are leads until opened | fixture |
| 7 | **Skills and docs** | evidence-first-research routes through `ar routes`; a new `research-routes` reference; README; site brief tool map | none |
| 8 | **Evals** | live cases: web research with built-in search, papers via OpenAlex/Crossref (free); offline cases: assisted app flow never submits, unavailable routes reported | live: free routes only |

Order: 1 → 2 → 3 → 4 → 5 → 7 → 8, then 6 (last30days is blocked on this machine anyway).

## Not in scope

- Unattended use of subscription apps.
- Vendoring third-party skills.
- Paid-route evals in CI: Deep Research API and Firecrawl runs are manual, with a cost cap.

## Done when

- `ar routes` reports every route truthfully on a fresh machine and on this one.
- Each route has unit tests on fixtures and its output passes `ar check`.
- The skills pick routes from `ar routes`, and say which ran and which could not.
- The evals include at least two live, free routes, plus an assisted-mode case that shows the agent never submits on the user's behalf.

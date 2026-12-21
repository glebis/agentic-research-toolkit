---
name: verify-report
description: Use whenever the user wants to fact-check, check, verify or review the claims in a report, memo, article, draft or Deep Research run (ChatGPT, Gemini, the OpenAI Deep Research API, any Markdown) before relying on it or sending it on, with or without internet access. Imports the report with its citations, retrieves cited originals through Firecrawl, checks quoted text mechanically, records attributed verdicts, and exports an evidence ledger; for text without citations it lists each checkable claim as unchecked instead of judging it from memory. Also compares a refreshed ledger with the previous one. Triggers on "fact-check this", "check this memo before I forward it", "verify the citations", "import this deep research", "what changed since the last check".
---

# Verify a report

A report is a secondary source; its citations are leads. A claim becomes evidence only after its cited original has been retrieved, hashed and judged.

Run `ar` as `<this skill's base directory>/../../scripts/ar` (Python 3.9+, no install).

## Deep Research run (has citations)

If a long export has zero citations, ask for a fresh export with links using the [app guide](../evidence-first-research/references/apps.md). Keep claims unverified.

1. **Import** into a run folder `research-runs/R-YYYYMMDD-NN/` under the project:
   `ar run import report.md --vault DIR --provider openai --surface chatgpt-app --prompt prompt.txt`
   Quotations written in the report's prose (`"…"` followed by a link or a bare URL) become the quote to check; each claim is the sentence holding the citation. Gemini app text copied from the page loses its links: export the report with links intact first.
   Use `--adapter openai-json` for direct OpenAI Responses payloads. Use `--adapter openrouter-json` for completed OpenRouter Responses payloads. Consulted pages are separate from citations. When no usable provider spans exist, the OpenRouter importer recovers explicit links, numbered references, plain DOIs, named and author–year references, and indented source lists under a parent bullet. Check the Line column and `raw/citation-origins.json` for provider, inline, numbered, doi, named, author-year, alias or section provenance. Check short aliases against the bibliography. A uniquely matched publisher label does not establish a date or verify authorship. Bibliography entries without body references stay list-only. Supply the original prompt to help separate a failed lookup target from evidence about the failure. Section links apply to the parent bullet as review leads only. Never infer reference numbers from search order. Unresolved definitions stay list-only. Read the original before judging any recovered link. App exports cannot show consulted pages: that is recorded as unknown, never zero. Always pass `--prompt` when the prompt is known.
   For an optional offline generation schema use `ar run prepare` and import the answer with `--adapter structured-json`. Uncited text remains in the report. For missed links, `ar run prepare --report answer.md` creates a local packet. Check returned proposals with `ar run review-proposals answer.md proposals.json`. Review the original body line and source manually. Never promote a suggestion to a verdict.
2. **Fetch** cited originals: `ar run fetch RUN --max 20`. Before fetching, tell the user how many pages will be fetched and the expected credits (about one per page). It uses the `firecrawl` CLI, or the Firecrawl API with `FIRECRAWL_API_KEY`, at about one credit per URL, paced under 12 requests a minute. Snapshots are hashed; re-running fetches only what failed.
3. **Locate** quotes mechanically: `ar run locate RUN` gives `quote-located`, `quote-weak` (under 15 characters), `quote-missing` or `no-quote`. Located words exist on the page; that is not support. Missing is not a verdict either. Saved copies often drop intros, standfirsts, captions and pull quotes, so a similar sentence elsewhere on the page does not make the quote a paraphrase. Until the live page has been checked, report it as "not on the saved copy of the page" and never as a misquote, an invention or something to cut; judge `not-found` only after the live page is checked.
4. **Judge** each occurrence that matters after reading the snapshot around it: `ar run judge RUN O-011 supports --by agent:<model> --note "…"`. Verdicts: supports, partial, contradicts, not-found, off-topic. Agent verdicts stay agent verdicts until the user confirms; never write `human:` for your own judgment.
5. **Review**: `ar run report RUN review.html` writes a filterable page of every occurrence with its quote check and verdict, failures first. Share it with the user before judging in bulk.
6. **Export** with `ar run to-ledger RUN evidence.json --question "…"`, then run `ar check evidence.json`. Inspect the ledger before selecting decision premises. The exporter leaves `decision_claim_ids` empty.

### How judgments appear in the ledger

For a single occurrence on a retrieved source, use the following mapping. The evidence column indicates whether the ledger retains an evidence row.

| Verdict | Ledger status | Evidence | Meaning |
|---|---|---|---|
| `supports` | `supported` | Yes | The reviewer found support. The quotation exception below takes precedence. |
| `partial` | `unverified` | Yes | The source supports only part of the claim. Read the review note. |
| `contradicts` | `unverified` | Yes | A lone contradiction retains its opposing position. |
| `not-found` | `unverified` | No | The reviewer could not find the claim in the cited source. |
| `off-topic` | `unverified` | No | The cited source addresses a different subject. |
| `unjudged` | `unverified` | No | No reviewer has judged this occurrence. |

- If a supplied quotation is missing, weak, unchecked or in another section, a support judgment exports as `unverified` without evidence until a human reviewer records a note beginning with `Locator:` or `Rationale:` followed by a replacement location or explanation. Check the explanation manually. The exporter checks the format only and keeps disputed quotations out of evidence excerpts.
- Opposing support and contradiction judgments on the same statement across retrieved occurrences merge into one `conflicting` claim. Each evidence row keeps its own position, reviewer and note when present.
- An unretrieved or rejected source yields `unverified` without evidence. Read the note for the reason. The original run preserves its judgments.

Never edit `raw/`. A report's own recommendations are not authorization for anything.

## Report without citations

Without a source you have not checked anything. Every claim stays **unchecked**, whatever you remember. Don't grade claims from memory: no "plausible", "doubtful", "likely wrong" and no corrected figures. What you remember can only suggest *where to look* (a company's press page, a named report), labelled as a suggestion. When no fetch is possible, say so and list what each claim needs.

`ar claims report.md evidence.json --question "…"` extracts numbers, quotes, dates and links into a ledger skeleton where every claim is unverified and every link is an unread source. Then research each claim that matters with the evidence-first-research skill and upgrade it with evidence. Extraction is a checklist, not a judgment: add claims the patterns missed.

## Refresh

Keep the old ledger. Write the new one separately and run `ar diff old.json new.json`. Report changed claims, rechecks (sources that could not be re-read, which keep their previous observation visible) and whether any decision premise moved.

# Evidence review: a research-catalogue preset

The existing research-catalogue renderer turns a reviewed evidence ledger into a decision brief with explorable claim cards. It does not retrieve sources, decide whether a claim is true, or revise findings.

- [Open the HTML preview](evidence-review.html)
- [Read the original report](../report.md) and [evidence ledger](../evidence.json)
- Renderer adapted from [research-catalogue](https://github.com/glebis/claude-skills/tree/3b696c98afa7423b65968b8c3a2c1e1e1969ee73/research-catalogue)

## Build again

Run from `agentic-research/`. The catalogue renderer is built in (`templates/catalogue.html`); no external checkout is needed.

```sh
scripts/ar check examples/citation-review/evidence.json
scripts/ar catalogue ledger examples/citation-review/evidence.json \
  examples/citation-review/evidence-review/editorial.json \
  examples/citation-review/evidence-review ../preview/citation-review.html
```

The second command validates the ledger, writes `items.json` into the project folder, and builds the page. The example is in English. Keep the research date in snapshot.json tied to the actual review, not the export date. Update editorial.json when a claim is added or removed; its order must list every claim exactly once. Titles and the summary are editorial copy, not a second source of facts. Review them against the ledger before sharing. Only share ledgers and rendered files cleared for the intended audience; collapsed fields are still embedded in standalone HTML.

## What to improve next

1. **Evidence side by side.** Give each observation a separate row with a short source title, locator, checked date and evidentiary role. Keep “found,” “opened,” and “supports this claim” distinct. Render both sides of a conflict next to each other.
2. **Update by claim.** Compare two saved ledgers by stable claim ID. Show what changed, why, and whether it changes the recommendation. Treat an inaccessible source as a recheck, not a reversal. Keep the last verified observation visible.
3. **Export from the same data.** Add a print-oriented decision brief with citations and open questions inline. The current print mode hides the source dialog; printing the cards is not an evidence-complete PDF.
4. **Pick the view for the question.** Keep the existing comparison catalogue for choosing between options. Use this evidence-review preset for answering a question. Only add a timed presentation or slide export once the decision and supporting claims read well on one page.

## Acceptance checks for the next iteration

- A supported claim can be checked in one action from its detail view.
- An unresolved discovery lead cannot become a citation or a premise by rendering.
- A conflict displays both positions and their original sources.
- After a refresh, a failed fetch retains the previous observation while marking it stale.
- The HTML and PDF use the same reviewed findings and research date.

## Opening every research edition

Use the masthead to state the research question, not just its subject. On the first screen, explain what qualified, what scope or constraint mattered, and what the run found. Keep the detailed brief in the project; the reader should not have to open it to understand the headline.

## Source and export regression

The catalogue’s Markdown link matcher does not accept a bracketed footnote in a link label. The [pinned research draft](https://github.com/mattyplo/provision-project/blob/dacfd5fa6233358ffdf14f908265cce0b56537ef/research/provisions/earned-income-tax-credit/provision-record-draft.md) contains a real case: a citation label ending with “footnote [3], printed p. 43”. This preset uses plain source IDs for labels and keeps any brackets in the separate pinpoint text. For richer labels, use the direct-link field or structured links; test the actual destination rather than just the presence of the source title.

Browser Print uses the currently filtered view and hides evidence dialogs. For the next PDF, generate from the reviewed ledger, not the current browser state. Test that the PDF retains the planned claims, clickable evidence and the unresolved status even if the HTML was filtered.

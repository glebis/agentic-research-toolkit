# Presentation

Render only after checking the facts, interpretation, and unresolved items. A renderer does not run research or verify evidence, and it never changes a candidate's standing.

| Command | Input | Output |
|---|---|---|
| `ar report SHORTLIST OUT.html --style swiss` | shortlist + its ledger | Single-column brief, oversized headings, numbered source links. No scripts or web fonts. |
| `ar report SHORTLIST OUT.html --style summary` | shortlist with a `brief` + its ledger | Executive summary for the person who decides: the ask, options, reasons, cost, risks, unknowns and what would reverse the advice. Evidence follows, on a new page in print. |
| `ar report SHORTLIST OUT.html --style tufte` | shortlist + its ledger | Serif editorial page; the ledger's excerpts and locators sit in the margin beside each candidate, below it on small screens. Every numeric limit is drawn as dots against its line. |
| `ar report FINDINGS OUT.html` | findings + its ledger | The same Tufte page for a question answered in sections, with figures: dots, bars, shares, slope, trend, small multiples, sparkline table, strip plot, scatterplot, tile map of Europe. Format and method: [charts.md](charts.md). |
| `ar stage SCENES.html DOCUMENT OUT.html` | scenes written by hand + findings, a shortlist or a ledger | Staged report: a page laid out for its subject, with a full-screen picture, large quotations, marks to count, and every claim folded below. Method: [staged.md](../skills/delivery/references/staged.md). |
| `ar catalogue shortlist SHORTLIST OUTDIR` | shortlist + its ledger | Filterable card/table catalogue with eligible, excluded and pending statuses. |
| `ar catalogue ledger LEDGER EDITORIAL PROJECT OUT.html` | ledger + editorial order/copy | Claim catalogue for answering a question rather than choosing an option. |
| `ar vault shortlist SHORTLIST OUTDIR` | shortlist + its ledger | Linked Open Knowledge Format notes: criteria, candidates, claims, sources, decision. Refuses an existing folder. |
| `ar vault ledger LEDGER OUTDIR` | evidence ledger | The same notes for research without a shortlist: every claim and source, with the claims the answer rests on listed first. |
| `ar export LEDGER\|SHORTLIST OUT.json` | either | One JSON file for other agents and tools. |

Run `ar layout OUT.html --shots DIR` on the finished page to measure its layout in many window shapes and in print, and to check that every line can be read against what is behind it. It needs Chrome.

Open the HTML directly or print it to A4 from the browser. Check that the question comes before the conclusion, eligibility is unchanged, and the sources link correctly. Review audience permissions before sharing; margin notes and collapsed catalogue fields are embedded in the file.

## For other agents and tools

`ar export` writes the question, answer, claims, sources and any verdicts as one JSON file. Its shape is fixed by [research.schema.json](../schemas/research.schema.json), JSON Schema 2020-12. A shortlist's decision becomes the answer; for a ledger, pass the written answer with `--answer FILE`. The `check` block says how many evidence values were compared with a saved page, so a reader can tell checked from unchecked. Saved pages and their paths are left out. Any field the format has no place for is named in a `review:` line.

`ar vault` writes [Open Knowledge Format](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) 0.3. Readers of that format decide how far to trust a note from its `verified` entries, which need a reviewer and a time. Record both `reviewed_by` and `reviewed_at` on a claim to fill them in; without a time, the reviewer is still shown but the claim reads as unverified.

A vault can optionally be published as a site with Workroom's site builder; select only notes cleared for that audience.

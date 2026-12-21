# Presentation

Render only after checking the facts, interpretation, and unresolved items. A renderer does not run research or verify evidence, and it never changes a candidate's standing.

| Command | Input | Output |
|---|---|---|
| `ar report SHORTLIST OUT.html --style swiss` | shortlist + its ledger | Single-column brief, oversized headings, numbered source links. No scripts or web fonts. |
| `ar report SHORTLIST OUT.html --style tufte` | shortlist + its ledger | Serif editorial page; the ledger's excerpts and locators sit in the margin beside each candidate, below it on small screens. |
| `ar summary SHORTLIST OUT.html` | shortlist with a `brief` + its ledger | Executive summary for the person who decides: the ask, options, reasons, cost, risks, unknowns and what would reverse the advice. Evidence follows, on a new page in print. |
| `ar catalogue shortlist SHORTLIST OUTDIR` | shortlist + its ledger | Filterable card/table catalogue with eligible, excluded and pending statuses. |
| `ar catalogue ledger LEDGER EDITORIAL PROJECT OUT.html` | ledger + editorial order/copy | Claim catalogue for answering a question rather than choosing an option. |
| `ar vault shortlist SHORTLIST OUTDIR` | shortlist + its ledger | Linked Open Knowledge Format notes: criteria, candidates, claims, sources, decision. Refuses an existing folder. |

Open the HTML directly or print it to A4 from the browser. Check that the question comes before the conclusion, eligibility is unchanged, and the sources link correctly. Review audience permissions before sharing; margin notes and collapsed catalogue fields are embedded in the file.

A vault can optionally be published as a site with Workroom's site builder; select only notes cleared for that audience.

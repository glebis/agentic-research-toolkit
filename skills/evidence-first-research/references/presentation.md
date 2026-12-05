# Report presentation

Render only after checking the facts, interpretation, and unresolved items. A template does not run research or verify evidence. The two formats currently accept the Toolkit's shortlist schema (question, scope, decision, sourced candidate metrics and explicit criteria), not arbitrary evidence ledgers.

From the Agentic Research Toolkit root:

```sh
python3 scripts/render_report.py INPUT.json REPORT.html --style tufte
```

- `swiss` (default): oversized headings, single-column brief, numbered source links.
- `tufte`: serif editorial layout, margin evidence beside each candidate, bibliography and anchored citations. Margin notes fall below the candidates on small screens.

Open the HTML directly or use the browser's A4 print command. Check that the question comes before the conclusion, eligibility is unchanged, and the sources link correctly. Review audience permissions before sharing; margin notes are part of the rendered file.

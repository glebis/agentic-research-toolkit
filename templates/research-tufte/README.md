# Tufte research report

An offline, print-friendly report inspired by the existing `tufte-report` skill. Serif text carries the narrative; margin notes show what each cited source establishes. On narrower screens the evidence follows each result. The layout does not require JavaScript or remote fonts. Use it when readers need to see the evidence beside the recommendation rather than click into cards.

Run `python3 scripts/render_report.py examples/search-api-shortlist/selection.json report.html --style tufte` from the Toolkit root. Print the result to A4 from the browser. The shortlist fixture fits on a single page with all three clickable source URLs.

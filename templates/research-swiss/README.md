# Swiss research report

Single-column, Helvetica-first standalone HTML. The introduction sits beneath the headline. A numbered recommendation, a flat shortlist and full source URLs follow. No cards, filters, scripts, external styles or web fonts.

From the project root:

```sh
python3 scripts/render_swiss_report.py \
  examples/search-api-shortlist/selection.json \
  preview/search-api-shortlist/search-api-shortlist-swiss.html
```

Open the file or print it from the browser. The A4 stylesheet uses black and white, tighter typography, no browser UI and unbroken candidate entries where they fit a page. Numbered references and clickable source URLs are included in print. Longer reports can flow to additional pages.

This is a presentation option for the shortlist dataset, not a second research method. The renderer reuses the same evidence gates as the vault and interactive catalogue. A screen layout change never changes eligibility or modifies the source vault.

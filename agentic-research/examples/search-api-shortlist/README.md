# Search API shortlist: live-documentation pilot

The question is whether a provider meets two explicit pilot constraints: no required payment card and at least 1,000 advertised basic search calls per month. This illustrative threshold is not a permanent Toolkit requirement. The figures come from provider documentation checked on 5 December 2026, not account usage or measured calls.

`shortlist.json` is the input; `evidence.json` is the ledger it cites. The shortlist records criteria and candidate observations, each pointing at a ledger claim, without ranking providers on untested properties. The built-in vault and catalogue projectors turn it into typed notes and a standalone page. The gate is a small hard-gate rule, not a scoring implementation: a documented breach excludes a candidate; unsourced or absent values stay pending; a pass is eligible for a trial and not a selection. The decision paragraph is authored, not calculated.

From `agentic-research/` (set `WORKROOM` to an existing local Workroom folder only for the optional site step):

```sh
mkdir -p ../preview
scripts/ar gate examples/search-api-shortlist/shortlist.json
scripts/ar report examples/search-api-shortlist/shortlist.json ../preview/search-api-report.html
scripts/ar report examples/search-api-shortlist/shortlist.json ../preview/search-api-summary.html --style summary
scripts/ar vault shortlist examples/search-api-shortlist/shortlist.json ../preview/search-api-shortlist/vault
scripts/ar catalogue shortlist examples/search-api-shortlist/shortlist.json ../preview/search-api-shortlist
python3 "$WORKROOM/src/runtime/site.py" build \
  --vault ../preview/search-api-shortlist/vault --out ../preview/search-api-shortlist/site \
  --include index.md --include decisions --include criteria --include candidates --include claims --include sources \
  --home decisions/shortlist.md --theme workroom
```

Open `../preview/search-api-shortlist/catalogue.html`, or the linked vault through `../preview/search-api-shortlist/vault/index.md`. The optional Workroom site starts at `../preview/search-api-shortlist/site/index.html`. Use a new vault directory for each projection; `ar vault shortlist` refuses an existing one. Local builds do not deploy anything.

The next decision-changing test is the same small set of real queries in Exa Lite and Tavily Basic, with independent review of relevance, source coverage, and text usable for verification. This pilot made no authenticated requests to the compared providers.

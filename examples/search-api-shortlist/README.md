# Search API shortlist: live-documentation pilot

The question is whether a provider meets two explicit pilot constraints: no required payment card and at least 1,000 advertised basic search calls per month. This illustrative threshold is not a permanent Toolkit requirement. The figures come from provider documentation checked on 5 December 2026, not account usage or measured calls.

`selection.json` is the input. It records criteria, candidate observations and source IDs without ranking providers on untested properties. The projector reuses the standalone **Open Knowledge Vault** generator and **Research Catalogue** renderer. It applies a small hard-gate decision rule, not the existing consumer-goods scoring implementation: a documented breach excludes a candidate; unsourced or absent values stay pending; a pass is eligible for a trial and not a selection. The decision paragraph is authored, not calculated.

From the repo root, set `VAULT_SKILL`, `CATALOGUE_SKILL` and `WORKROOM` to the corresponding existing local folders:

```sh
mkdir -p preview
python3 scripts/elimination_to_vault.py examples/search-api-shortlist/selection.json preview/search-api-shortlist \
  --vault-tool "$VAULT_SKILL/scripts/vault.py" \
  --catalogue-builder "$CATALOGUE_SKILL/scripts/build.py"
python3 "$WORKROOM/src/runtime/site.py" build \
  --vault preview/search-api-shortlist/vault --out preview/search-api-shortlist/site \
  --include index.md --include decisions --include criteria --include candidates --include sources \
  --home decisions/shortlist.md --theme workroom
```

Open `preview/search-api-shortlist/catalogue.html`, or open the linked vault through `preview/search-api-shortlist/vault/index.md`. The Workroom site starts at `preview/search-api-shortlist/site/index.html`. Use a new directory for the next projection; neither the adapter nor this example modifies an existing vault. Local builds do not deploy anything.

The next decision-changing test is the same small set of real queries in Exa Lite and Tavily Basic, with independent review of relevance, source coverage, and text usable for verification. This pilot made no authenticated requests to the compared providers.

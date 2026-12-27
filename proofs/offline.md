# Offline proofs

Every example rebuilt through `scripts/ar` in a fresh temporary folder with `PATH=/usr/bin:/bin` and no API keys. 28 of 28 steps behaved as expected. Refusals marked below are expected guards.

| Step | Command | Result | First line of output |
|---|---|---|---|
| Ledger: DOI worked case | `ar check doi.json` | pass | Looked up 0 of 5 evidence values in saved pages. |
| Ledger: citation-review pilot | `ar check examples/citation-review/evidence.json` | pass | Looked up 0 of 7 evidence values in saved pages. |
| Ledger: search-API pilot | `ar check examples/search-api-shortlist/evidence.json` | pass | Looked up 0 of 6 evidence values in saved pages. |
| Gate: search-API pilot | `ar gate examples/search-api-shortlist/shortlist.json` | pass | eligible  Tavily |
| Report: Swiss | `ar report examples/search-api-shortlist/shortlist.json swiss.html --style swiss` | pass | swiss.html |
| Report: Tufte | `ar report examples/search-api-shortlist/shortlist.json tufte.html --style tufte` | pass | tufte.html |
| Report: executive summary | `ar report examples/search-api-shortlist/shortlist.json summary.html --style summary` | pass | summary.html |
| Ledger: ai-adoption-europe | `ar check examples/ai-adoption-europe/evidence.json` | pass | Looked up 0 of 55 evidence values in saved pages. |
| Report with charts: ai-adoption-europe | `ar report examples/ai-adoption-europe/findings.json ai-adoption-europe.html` | pass | ai-adoption-europe.html |
| Ledger: electricity-prices-europe | `ar check examples/electricity-prices-europe/evidence.json` | pass | Looked up 0 of 36 evidence values in saved pages. |
| Report with charts: electricity-prices-europe | `ar report examples/electricity-prices-europe/findings.json electricity-prices-europe.html` | pass | electricity-prices-europe.html |
| Ledger: co2-observation | `ar check examples/co2-observation/evidence.json` | pass | Looked up 0 of 8 evidence values in saved pages. |
| Report with charts: co2-observation | `ar report examples/co2-observation/findings.json co2-observation.html` | pass | co2-observation.html |
| Staged report | `ar stage examples/electricity-prices-europe/staged.html examples/electricity-prices-europe/findings.json staged.html` | pass | staged.html |
| Catalogue: shortlist | `ar catalogue shortlist examples/search-api-shortlist/shortlist.json cat` | pass | {"output": "./cat/catalogue.html", "items": 3, "html_bytes": 64996} |
| Catalogue: claims from ledger | `ar catalogue ledger examples/citation-review/evidence.json ./examples/citation-review/evidence-review/editorial.json ./examples/citation-review/evidence-review claims.html` | pass | {"output": "./claims.html", "items": 5, "html_bytes": 68300} |
| Vault: shortlist notes + audit | `ar vault shortlist examples/search-api-shortlist/shortlist.json vault-out` | pass | {"vault": "vault-out", "notes": 22, "candidates": 3, "claims": 6} |
| Vault: refuses to overwrite | `ar vault shortlist examples/search-api-shortlist/shortlist.json vault-out` | pass | ar vault: vault-out already exists; choose a new directory |
| Vault: init for imported runs | `ar vault init v --title Proof vault` | pass | {"created": ["sources/index.md", "concepts/index.md", "claims/index.md", "decisions/index.md", "procedures/ind |
| Run: import Deep Research report | `ar run import fixture/report.md --vault v --provider fixture --surface markdown --title Proof run` | pass | v/research-runs/R-20261227-01 |
| Run: fetch without Firecrawl refuses | `ar run fetch v/research-runs/R-20261227-01` | pass | ar run: no fetcher: install the firecrawl CLI or set FIRECRAWL_API_KEY |
| Run: judge rejects unattributed verdict | `ar run judge v/research-runs/R-20261227-01 O-001 supports --by claude` | pass | ar run: --by must be agent:<id> or human:<id> |
| Run: unjudged run exports a valid ledger | `ar run to-ledger v/research-runs/R-20261227-01 run-ledger.json` | pass | run-ledger.json |
| Run: exported ledger checks | `ar check run-ledger.json` | pass | Looked up 0 of 0 evidence values in saved pages. |
| Claims: skeleton from uncited report | `ar claims examples/citation-review/report.md claims.json --question What does the pilot report claim?` | pass | 3 claims, 6 sources -> claims.json |
| Claims: skeleton checks | `ar check claims.json` | pass | Looked up 0 of 0 evidence values in saved pages. |
| Authority: classify pilot sources | `ar authority examples/citation-review/evidence.json` | pass | S1	unknown	hn.algolia.com |
| Diff: identical ledgers | `ar diff examples/search-api-shortlist/evidence.json examples/search-api-shortlist/evidence.json` | pass | { |

Outputs: swiss.html 11,651 bytes, tufte.html 249,643 bytes, cat/catalogue.html 64,996 bytes, claims.html 68,300 bytes; vault 22 notes.

Regenerate with `python3 proofs/run_offline.py`. The unit suite (`python3 -m unittest discover -s tests` in `agentic-research/`) covers the same rules in isolation.

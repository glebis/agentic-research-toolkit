# Live refresh: search-API pilot, 6 December 2026

**Question.** Do the three providers still meet the pilot's gates (no payment card; at least 1,000 basic search calls a month) one day after the original check?

**Route.** Firecrawl CLI scrape of each provider's own pricing page (3 credits), read by the agent, written into a new ledger. Raw page snapshots were kept locally and are not published; the ledger keeps the excerpts. The original 5 December ledger is untouched.

| Provider | Today's excerpt (owner page) | Gate result |
|---|---|---|
| Tavily | "You get 1,000 free API Credits every month. No credit card required." · Basic Search: "Each request costs 1 API credit." | Eligible (1,000 ≥ 1,000, inclusive) |
| Exa | "$10 credits a month plus a $10 bonus, no payment method required" · "$10 of free credits per month (about 2,500 Lite searches)" | Eligible |
| Firecrawl | "No cost, no card, no hassle." · "1,000 credits / month … 500 searches or 1,000 pages scraped" | Excluded (500 < 1,000) |

## What the plugin reported

```sh
ar check proofs/live-refresh/evidence.json          # valid; 2 premises still lack human review
ar gate  proofs/live-refresh/shortlist.json          # eligible Tavily, eligible Exa, excluded Firecrawl
ar diff  agentic-research/examples/search-api-shortlist/evidence.json proofs/live-refresh/evidence.json \
  --old-shortlist agentic-research/examples/search-api-shortlist/shortlist.json \
  --new-shortlist proofs/live-refresh/shortlist.json
```

```json
{"decision_affected": false, "review": ["exa-monthly-calls", "tavily-monthly-calls"], "rechecks": [], "standings": []}
```

All six claims show `evidence` changes: the 5 December ledger held paraphrased notes as field values; the refresh replaces them with verbatim excerpts and exact locators. No status changed and no candidate moved, so the decision is not affected; the two decision premises are listed for human review because their evidence text changed.

## What this run changed in the plugin

- The first version of `ar diff` marked any evidence change on a decision premise as `decision_affected: true`. This refresh showed that is a false alarm when only the wording of identical evidence improves. `decision_affected` now covers status changes, removals and premise-list changes; evidence changes on premises go to `review`.
- Exa's page says *about* 2,500 Lite searches. The claim statement now says "about"; the gate is unaffected because the floor is 1,000.

## Limits

This verifies advertised allowances, not account behaviour, relevance or measured cost. The next decision-changing test is unchanged: the same small query set through Exa Lite and Tavily Basic, judged for source relevance and usable text.

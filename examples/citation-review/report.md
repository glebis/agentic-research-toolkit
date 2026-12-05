# Where to find firsthand workflows for checking AI research citations

**Decision.** Use public-web search to discover discussions and GitHub issue search to find worked artifacts. In this pilot, GitHub yielded the strongest verified example. Keep Hacker News as a secondary source, not a required step. The result is not a general ranking of search providers.

## What passed review

On November 22, the author of [provision-project issue #39](https://github.com/mattyplo/provision-project/issues/39#issue-39) documented an actual audit of 27 references across 24 URLs and linked the [completed citation inventory](https://github.com/mattyplo/provision-project/blob/research/eitc-comparison-initial-audit-20261116/research/provisions/earned-income-tax-credit/outbound-citation-inventory-final.md). The useful distinction: a URL may be reachable, a PDF may be downloaded, and text may be extracted, without any of that proving the specific claim. The audit was completed; the proposed automated pipeline was not evidence of a shipped workflow.

**Implication for the skill:** keep access, extraction and claim support as separate observations. Route inaccessible sources or failed extraction to review without setting the claim to false.

## What did not pass

- **Hacker News:** two bounded [Algolia API](https://hn.algolia.com/api) searches returned three and zero hits. The three discovery hits did not describe someone checking citations in an AI research report. This does not imply HN has no useful examples.
- **GitHub:** two public issue searches returned five candidates each for inspection. One met the brief with a dated primary account and a linked artifact. High overall hit counts were not treated as evidence of relevance.
- **Reddit:** public web search surfaced a [thread with firsthand descriptions](https://www.reddit.com/r/AIToolTalks/comments/1y4i4bt/how_are_you_evaluating_the_reliability_of/). The original view showed relative dates; this run did not independently verify the exact UTC timestamps. Treat it as a lead rather than count it as a dated, accepted case.

See [[brief|the brief]] and the adjacent evidence.json and discovery.json. This was an agent-led run using public APIs and original pages, not an autonomous Deep Research-to-Deep Research benchmark. The structural checker cannot verify that an assertion really follows from a source; that was reviewed separately.

## Later provenance check

A direct recount of the [merged Markdown record](https://github.com/mattyplo/provision-project/blob/dacfd5fa6233358ffdf14f908265cce0b56537ef/research/provisions/earned-income-tax-credit/provision-record-draft.md) confirms **27 link occurrences and 24 distinct external URLs**. The [November 28 closeout](https://github.com/mattyplo/provision-project/blob/b608b87aba4d95f74d13e9ba75ddb8ad488255f6/research/provisions/earned-income-tax-credit/closeout-20261128.md) explicitly does **not** certify the older access and extraction breakdown or the new claim confirmations: the underlying source responses were not available for inspection. Those earlier classifications are historical reports, not verified evidence. The inventory remains a useful example precisely because the later review limits what can be claimed. Issue #39 remains a proposal, not proof that the pipeline shipped.

The [paired browser/API evaluation brief](comparison-brief.md) uses this case. Neither Deep Research route has been run for that evaluation.

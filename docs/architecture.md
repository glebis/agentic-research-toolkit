# Architecture

## One plugin, no duplicate logic

```
.claude-plugin/marketplace.json        marketplace "agentic-research-toolkit"
agentic-research/                      the plugin
  .claude-plugin/plugin.json
  scripts/ar                           shell entry → lib/ar.py (Python 3.9+, stdlib only)
  lib/agentic_research/
    urls.py        the only URL policy (HTTP(S), host, no user info, no spaces or ")")
    ledger.py      evidence ledger v1 validation + review warnings
    pagecheck.py   looks evidence values up in saved pages; writes and compares verdict tables
    gates.py       the only elimination rule (inclusive min/max, supported claims decide)
    shortlist.py   shortlist@1 loader: validates its ledger, evaluates gates, formats numbers
    report.py      Swiss and Tufte HTML            templates/swiss.html, tufte.html
    stage.py       staged pages from written scenes templates/stage.html
    findings.py    findings@1 loader: an answer in sections with charts
    charts.py      standalone SVG figures; every mark traces to a claim
    catalogue.py   filterable catalogue            templates/catalogue.html
    vault.py       Open Knowledge Format notes
    runs.py        Deep Research import, fetch, locate, judge, to-ledger
    claims.py      claim extraction into an unverified ledger skeleton
    authority.py   source authority classification
    diff.py        refresh comparison by claim ID
    cli.py         `ar` subcommands
  skills/evidence                      rules, ledger and shortlist formats
  skills/delivery                      presets, layout check and critique for a finished page
  docs/                                guides for routes, app exports, runs and presentation
  examples/  tests/
proofs/    comparison with the weighted generator, offline rebuild, live refresh
```

Every renderer (report, catalogue, vault) reads a `Shortlist` object produced by `shortlist.py`, so eligibility is computed once. Every command that reads sources validates the ledger through `ledger.py` first. There is one URL check and one number formatter.

## What came from where

| Previous home | Now | Changed on the way in |
|---|---|---|
| evidence-first-research skill + `check_evidence.py` | evidence skill + `ledger.py` | Optional `authority`, `origin`, `reviewed_by`; warnings for unreviewed premises and single-origin evidence. |
| `elimination_to_vault.py`, `render_swiss_report.py`, `render_report.py` | `gates.py`, `shortlist.py`, `report.py`, `vault.py`, `catalogue.py` | Shortlist cites ledger claims instead of carrying its own sources; `max` limits; no example-specific values in code; exact number formatting. |
| research-runs skill | `runs.py`, `docs/deep-research-runs.md` | Fetch through the Firecrawl CLI or API (no dependency on another skill); new `to-ledger` export. |
| fact-checker skill | `claims.py` | Extraction only; general count and date patterns; URLs masked before matching; output is a valid ledger skeleton. |
| elimination-research domain classifier | `authority.py` | Reduced to five authority levels with a registry and owner domains. |
| research-catalogue skill + `ledger_to_items.py` | `catalogue.py` | Multi-paragraph intro built in (no post-render regex patch); shortlist and ledger projections. |
| open-knowledge-vault skill | `vault.py` | No PyYAML; claim notes added; refuses existing folders. |

Not included: elimination-research's weighted consumer-goods scorer, image search and ownership-cost model. They answer "which is best", not "which is allowed", and its scorer stops on any missing metric ([comparison](../proofs/comparison.md)). Use that skill separately and label its results.

## Rules that are deliberately fixed

- Limits are inclusive. Only `supported` claims pass or fail a gate; everything else is pending. A verified failure excludes regardless of unknowns.
- An `unverified` claim may carry evidence (for example, a contradicting source) but can never be a decision premise.
- Agent judgments are `agent:<id>`; `human:` is only written for the user's confirmation.
- A source that cannot be re-read on refresh is a recheck, not a reversal. Evidence changes on a premise go to review; only status changes, removals or a changed premise list mark the decision as affected.
- `ar papers`, `ar search`, `ar stats compare`, `ar firsthand search`, `ar history url`, Deep Research API calls and `ar run fetch` use the network. `ar dr open` can launch a browser. Use `--print-only` for a local handoff.

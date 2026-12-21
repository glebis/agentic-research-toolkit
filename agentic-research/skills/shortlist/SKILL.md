---
name: shortlist
description: Choose among candidate products, tools, services, vendors or providers by eliminating on explicit hard constraints (budget ceiling, required features, minimum quotas) with every value traced to an evidence ledger. A verified breach excludes; anything unverified stays pending; a pass means eligible for a trial, not selected. Use for "which of these fits", "shortlist options under a budget", "rule out what fails our requirements", or refreshing an earlier shortlist. Not for weighted taste rankings without hard limits.
---

# Shortlist by hard gates

Eliminate, don't rank. The decision rule is fixed for the whole plugin:

- **Inclusive limits.** A criterion has `min`, `max` or both; `min ≤ value ≤ max` passes. €200 against a €200 ceiling passes.
- **Only supported claims decide.** Each observation cites a ledger claim. If the value is missing, or its claim is an inference, a conflict or unverified, the criterion is unknown and the candidate is **pending**, never excluded. An unclear basis (tax, currency, plan tier, region) is an unverified claim, so it stays pending.
- **A verified breach excludes**, even when other criteria are unknown. Keep excluded candidates and their reasons in every output.
- **Eligible is not chosen.** The decision paragraph is authored by you and confirmed by the user; the gate never picks a winner.

Run `ar` as `<this skill's base directory>/../../scripts/ar` (Python 3.9+, no install).

## Workflow

1. **Intake.** Ask for the hard limits and the purchase market or account context before researching; use cenno or AskUserQuestion when available. Translate each limit into a criterion with a unit. Convert every observation to the criterion's unit before gating (€480/year → €40/month; 100 hours → 6,000 minutes) and keep the original figure and the conversion in the claim's evidence value, so the user can check the arithmetic. Soft preferences go into the decision text, not into gates.
2. **Collect evidence** with the evidence-first-research skill: one ledger claim per candidate per criterion, from the owner of the fact where possible, with a locator and an excerpt or field value.
3. **Write the shortlist** per [format.md](references/format.md). It holds no sources of its own; `ledger` points to `evidence.json`.
4. **Gate.** `ar gate shortlist.json` (add `--json` for machine output). Fix every `review:` warning: a "never states" warning means the number you typed does not appear in the cited claim or evidence. With more than a handful of candidates, always gate with `ar gate` rather than by reading: it applies inclusive limits and keeps unknowns pending without fatigue.
5. **Decide and present.** Write `decision` from the standings. Render with `ar report shortlist.json out.html --style swiss|tufte`, `ar catalogue shortlist shortlist.json OUTDIR`, or `ar vault shortlist shortlist.json OUTDIR`.
   - **Someone else has to approve it** (a CEO, CTO, budget owner or client): add a `brief` and run `ar summary shortlist.json summary.html`. It gives one page with the ask first, then the evidence behind each reason. Write the reasons from supported claims, name what is still unknown, and say what would reverse the advice. Leave out a field you have no basis for: the page prints "Not stated", which is better than an invented cost or risk. Fields are in [format.md](references/format.md).
6. **Refresh** in a new folder: re-check sources into a new ledger, copy the shortlist, then `ar diff old/evidence.json new/evidence.json --old-shortlist old/shortlist.json --new-shortlist new/shortlist.json`. A source that could not be re-read is a recheck, not a reversal.

## Weighted scoring

The standalone elimination-research skill ranks consumer goods with fixed weights. Its scores are not hard gates and must not be mixed into a shortlist. If both run, label which calculation produced which result.

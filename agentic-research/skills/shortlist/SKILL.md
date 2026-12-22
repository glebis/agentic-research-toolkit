---
name: shortlist
description: Shortlist products, tools, services or vendors on hard limits (budget ceiling, required features, minimum quotas) when each value must be checked at its source and the result has to stand up to review. Records every value in an evidence ledger with source and check date, decides with `ar gate`, and can render a report page. A verified breach excludes; anything unverified stays pending; a pass means eligible for a trial, not selected. Use for "find me an X under €Y that has Z", "check this comparison against the vendors' pages", "which vendors meet our requirements, with sources", "rule out what fails and document why", or refreshing an earlier shortlist. Not for filtering a list or notes the user already trusts, or for weighted taste rankings without hard limits.
---

# Shortlist by hard gates

Eliminate, don't rank. The decision rule is fixed for the whole plugin:

- **Inclusive limits.** A criterion has `min`, `max` or both; `min ≤ value ≤ max` passes. €200 against a €200 ceiling passes.
- **Only supported claims decide.** Each observation cites a ledger claim. If the value is missing, or its claim is an inference, a conflict or unverified, the criterion is unknown and the candidate is **pending**, never excluded. An unclear basis (tax, currency, plan tier, region) is an unverified claim, so it stays pending.
- **A verified breach excludes**, even when other criteria are unknown. Keep excluded candidates and their reasons in every output.
- **Eligible is not chosen.** The decision paragraph is authored by you and confirmed by the user; the gate never picks a winner.

Run `ar` as `<this skill's base directory>/../../scripts/ar` (Python 3.9+, no install).

## Workflow

State no verdict, not even a provisional one, until steps 2 to 4 are done. The ledger and the gate are required for every shortlist, however small and however obvious the answer looks. A script of your own does not replace them.

1. **Intake.** Take the hard limits from the request; ask (with cenno or AskUserQuestion when available) only for a missing limit, market or account context that would change the result. Turn each limit into a criterion with a unit. Soft preferences go into the decision text, not into gates.
2. **Ledger.** Open each source (a live page through the evidence-first-research skill, or a saved copy the user supplied) and write `evidence.json`: one source per page with its URL and check date, and one claim per candidate per criterion with a locator and the value as printed. Convert to the criterion's unit and put both figures in the evidence value ("€480/year = €40/month"). A page that couldn't be opened is `blocked` or `missing`; its claims, and values a page doesn't state, are `unverified` with a note. A draft or a colleague's notes are leads, not sources: list every value that differs from its page.
   Each source's `route` is `browser`, `api` or `imported`; use `imported` for saved pages the user supplied.
3. **Shortlist.** Write `shortlist.json` per [format.md](references/format.md), with `ledger` pointing to `evidence.json` and "Pending gate" as the decision.
4. **Gate.** Run both commands and fix every "never states" warning, which means the number you typed does not appear in the cited claim:

   ```sh
   AR="<this skill's base directory>/../../scripts/ar"
   "$AR" check evidence.json && "$AR" gate shortlist.json
   ```

   For more than a few candidates, write both files with one short script. The smallest working pair:

   ```sh
   cat > build.py <<'EOF'
   import json
   sources = [{"id": "acme", "url": "https://acme.example/pricing", "checked_on": "2026-12-01", "status": "read", "route": "browser"},
              {"id": "bolt", "url": "https://bolt.example/pricing", "checked_on": "2026-12-01", "status": "missing", "route": "browser"}]
   # claim id: (statement, source, locator, value as printed plus conversion) or (statement, None, None, why unknown)
   rows = {"acme-price": ("Acme costs €40 a month", "acme", "Pricing table, Team", "€480/year = €40/month"),
           "bolt-price": ("Bolt's price is unknown", None, None, "Page was not saved")}
   claims = [{"id": k, "statement": s, "status": "supported", "reviewed_by": "agent:claude", "evidence": [{"source_id": src, "locator": loc, "value": v}]}
             if src else {"id": k, "statement": s, "status": "unverified", "evidence": [], "note": v} for k, (s, src, loc, v) in rows.items()]
   json.dump({"schema_version": 1, "question": "Which vendor costs at most €50 a month?", "sources": sources, "claims": claims,
              "decision_claim_ids": ["acme-price"]}, open("evidence.json", "w"), ensure_ascii=False, indent=1)
   json.dump({"schema": "agentic-research/shortlist@1", "title": "Vendors under €50", "question": "Which vendor costs at most €50 a month?",
              "scope": "Price only.", "date": "2026-12-01", "decision": "Pending gate", "ledger": "evidence.json",
              "criteria": [{"id": "price", "title": "Price per month", "unit": "EUR", "max": 50}],
              "candidates": [{"id": "acme", "name": "Acme", "observations": {"price": {"value": 40, "claim": "acme-price"}}},
                             {"id": "bolt", "name": "Bolt", "observations": {"price": {"value": None, "claim": "bolt-price"}}}]},
             open("shortlist.json", "w"), ensure_ascii=False, indent=1)
   EOF
   python3 build.py
   ```

5. **Decide and present.** Copy every verdict from the gate's output, then write `decision`. For each verdict give the deciding value, its source and its check date, and say which figures in a draft were wrong. A draft figure is contradicted only when its source states a different value; if the source leaves the value out, report it as unknown, not contradicted. Render with `ar report shortlist.json out.html --style swiss|tufte`, `ar catalogue shortlist shortlist.json OUTDIR`, or `ar vault shortlist shortlist.json OUTDIR` when a page is wanted.

   **When someone else has to approve it** (a CEO, CTO, budget owner or client), add a `brief` to `shortlist.json` once the gate has run, then run `ar gate` again and `ar summary shortlist.json summary.html`. It gives one page with the ask first, followed by the evidence behind each reason. List only candidates the gate passed under `recommends`, take the reasons from supported claims, name what is still unknown, and say what would reverse the advice. Leave out a field you have no basis for: the page prints "Not stated", which is better than an invented cost or risk. Fields are in [format.md](references/format.md).
6. **Refresh** in a new folder: re-check sources into a new ledger, copy the shortlist, then `ar diff old/evidence.json new/evidence.json --old-shortlist old/shortlist.json --new-shortlist new/shortlist.json`. A source that could not be re-read is a recheck, not a reversal.

## Weighted scoring

The standalone elimination-research skill ranks consumer goods with fixed weights. Its scores are not hard gates and must not be mixed into a shortlist. If both run, label which calculation produced which result.

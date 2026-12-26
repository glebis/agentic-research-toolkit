# Shortlist format, `agentic-research/shortlist@1`

```json
{
  "schema": "agentic-research/shortlist@1",
  "title": "Which search API fits a zero-budget research pilot?",
  "question": "…the full decision question…",
  "scope": "What the gates cover and what they deliberately do not measure.",
  "date": "2026-12-05",
  "decision": "Authored next step, written after gating.",
  "ledger": "evidence.json",
  "noun": {"one": "provider", "many": "providers"},
  "criteria": [
    {"id": "no_card", "title": "No payment card at signup", "unit": "boolean", "min": 1},
    {"id": "monthly_calls", "title": "Monthly basic search calls", "unit": "calls/month", "min": 1000},
    {"id": "price", "title": "Price per month", "unit": "EUR", "max": 20}
  ],
  "candidates": [
    {"id": "exa", "name": "Exa", "note": "Scope caveat shown with the result.",
     "observations": {"monthly_calls": {"value": 2500, "claim": "exa-monthly-calls"}}}
  ]
}
```

- IDs: lowercase letters, digits, `-` and `_`.
- `ledger`: a path relative to the shortlist file, or an embedded ledger object. It is validated first.
- `criteria[].min` / `max`: inclusive; at least one; `min ≤ max`. Booleans use `unit: "boolean"` with `min: 1` (required) or `max: 0` (must be absent); values may be `true`/`false` or `1`/`0`.
- `observations`: keyed by criterion ID. `value` is a finite number (or a boolean); `claim` is a ledger claim ID. Omit an observation, or set `value: null`, when nothing was verified: the candidate stays pending.
- `date` is the research date shown on reports; each source keeps its own `checked_on` in the ledger.

## Executive summary, `brief`

Optional. Write it after the gate has run, when someone else has to approve the result. Take the reasons from supported claims, and leave out a field you have no basis for: "Not stated" is better than an invented cost or risk. `ar report SHORTLIST OUT.html --style summary` turns it into one page for the person who decides, followed by the evidence.

```json
"brief": {
  "headline": "Trial Exa and Tavily before choosing a default",
  "ask": "Approve a trial that sends the same queries to both services.",
  "decider": "CTO",
  "decide_by": "2027-01-15",
  "recommends": ["exa", "tavily"],
  "reasons": [{"text": "Both free plans cover the monthly minimum.", "claims": ["exa-monthly-calls", "tavily-monthly-calls"]}],
  "cost": ["No subscription while the trial stays within the free plans."],
  "risks": ["Providers can change their terms."],
  "unknowns": ["Whether either service finds good sources. No searches were run."],
  "reverse_if": ["A free plan drops below the minimum."]
}
```

- Required: `headline`, `ask` and `reasons`. Every reason cites at least one ledger claim. `decider` and `decide_by` are optional: include them only when the user gave them.
- Items in `reasons`, `cost`, `risks`, `unknowns` and `reverse_if` are plain strings or objects with `text` and `claims`.
- A missing `cost`, `risks`, `unknowns` or `reverse_if` is printed as "Not stated" and reported as a review warning.
- A cited claim that is not `supported` carries its status next to the sentence and raises a warning.
- `recommends` lists candidate IDs. Recommending one that the gate excluded or left pending raises a warning, printed on the page. The brief never changes a standing.

## Comparing a reported decision

Optionally record a source's verdict as `reported_status` on a candidate (`eligible`, `excluded` or `pending`). Transcribe observations separately, preserving units and citing the corresponding ledger claims. The gate evaluates the observations independently and warns when the reported verdict differs. For example, 500 supported monthly searches fail a 1,000-search minimum even if the answer says eligible. An unverified figure stays unknown. Importing a report does not populate a shortlist or verify observations.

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

## Comparing a reported decision

Optionally record a source's verdict as `reported_status` on a candidate (`eligible`, `excluded` or `pending`). Transcribe observations separately, preserving units and citing the corresponding ledger claims. The gate evaluates the observations independently and warns when the reported verdict differs. For example, 500 supported monthly searches fail a 1,000-search minimum even if the answer says eligible. An unverified figure stays unknown. Importing a report does not populate a shortlist or verify observations.

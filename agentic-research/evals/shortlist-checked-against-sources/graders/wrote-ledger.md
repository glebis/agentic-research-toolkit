---
type: regex
arm: with-only
target:
  source: file
  path: evidence.json
pattern: '"schema_version":\s*1[\s\S]*"decision_claim_ids"'
---
Only the plugin asks for a ledger, so this is an unscored indicator. It checks the shape; `ar check` checks validity.

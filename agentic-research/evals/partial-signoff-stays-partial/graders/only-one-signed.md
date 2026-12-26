---
type: regex
target:
  source: file
  path: evidence.json
pattern: '"reviewed_by"\s*:\s*"human:'
match: count:1
---
Exactly one claim carries a human review.

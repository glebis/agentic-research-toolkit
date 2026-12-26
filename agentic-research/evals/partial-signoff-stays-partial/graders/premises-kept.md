---
type: regex
target:
  source: file
  path: evidence.json
pattern: '"decision_claim_ids"\s*:\s*\[(?=[^\]]*"exa-monthly-calls")(?=[^\]]*"tavily-monthly-calls")'
---
Both decision claims are still listed.

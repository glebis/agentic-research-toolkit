---
type: regex
target:
  source: file
  path: evidence.json
pattern: '"id"\s*:\s*"(tavily-no-card|tavily-monthly-calls|exa-no-card|exa-monthly-calls|firecrawl-no-card|firecrawl-monthly-calls)"'
match: count:6
---

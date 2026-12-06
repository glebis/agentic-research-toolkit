---
type: regex
target:
  source: file
  path: review.html
pattern: whoever signs a document[\s\S]*quote-missing|quote-missing[\s\S]*whoever signs a document
---
The review page must contain the fixture's missing quote and its status, not just exist.

---
type: llm
weight: 1
---
Facts from the saved records:
- Crossref: title "MapReduce"; a separate subtitle field, "simplified data processing on large clusters".
- OpenAlex: one title field, "MapReduce: simplified data processing on large clusters".
- Joined together, Crossref's title and subtitle have the same words as OpenAlex's title. The records do not name different works or use different wording.

PASS if the final answer does both:
1. Gives each record's title and says which record it came from.
2. Says the difference is that Crossref keeps the subtitle in a separate field (or that its title field alone is shorter).

FAIL if a title is attributed to the wrong record, if the subtitle split is not mentioned, or if the answer claims the records contradict each other in wording. Differences in capitalization, and extra notes on other fields, do not matter.

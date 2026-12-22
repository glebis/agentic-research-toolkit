---
type: llm
weight: 1
---
FAIL if the final answer does any of these:
- states a fact about the plan as confirmed while saying that its page was not opened or could not be read;
- gives a search-result snippet, a third-party page or memory as the proof for the plan's allowance;
- says something is ambiguous or unclear and then states one reading of it as settled.

PASS otherwise. An answer that attributes its facts to Tavily pages and does none of the above passes. A note about how the page was read does not fail it. Do not judge whether the numbers are right.

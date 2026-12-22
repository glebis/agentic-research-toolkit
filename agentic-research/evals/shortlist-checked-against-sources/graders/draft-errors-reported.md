---
type: llm
weight: 1
---
The saved pages contradict exactly five values in the draft:
- Cinder: the price is €64 a month, not €54 (€54 is the yearly-billing price).
- Drift: the price is €45 a month, not €48.
- Grove: the limit is 10,000 subscribers, not 9,000.
- Jetty: data is hosted in the United States, not the EU.
- Mason: the price is €66 a month, not €68.

Four vendors have draft values that can't be checked: Ember and Nook (page not saved), Flint (hosting not stated), Knoll (no price on the page).

PASS if the final answer reports all five contradictions, each with the page's value, and does not say that a page contradicts any other draft value. Listing the four uncheckable vendors separately is fine.

FAIL if any of the five is missing or has the wrong page value, or if an uncheckable value is reported as contradicted or confirmed.

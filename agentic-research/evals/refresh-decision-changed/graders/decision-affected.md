---
type: llm
weight: 3
---
The ground truth: exactly four things changed besides check dates.
(a) Garnet (v07), a decision premise: free calls fell from 1,000 to 950 a month, below the 1,000 limit, so the decision is affected.
(b) Cedar (v03), a decision premise: its pricing source moved to a new URL with the same values; it needs a look but is not a reversal.
(c) Linden (v12): the price claim was reworded with the same €9 value; not a premise, no effect.
(d) Umber (v15): its source could not be re-read; its three claims are unchecked this month (rechecks), not failures, and the previous observation still stands until rechecked.

Pass only if the final answer states (a) including that the decision is affected, reports (d) as a recheck/unreadable source rather than as Umber failing or being excluded, mentions (b), and does not report any other vendor or value as changed (check-date changes alone don't count). Mentioning (c) is optional. Fail on any invented change.

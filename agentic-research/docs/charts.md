# Findings with charts, `agentic-research/findings@1`

A findings file answers a question in sections, with figures. It holds no sources of its own: `ledger` points to `evidence.json`, and every plotted number cites a claim there. Render it with `ar report findings.json out.html`.

A shortlist needs no chart specification. Its Tufte report draws every numeric limit with at least two verified values.

## 1. Establish the comparison

Write the answer first. Then name the comparison a reader must see to believe it; that comparison is the figure. Everything else stays in the ledger.

- Record what one row means, the unit, the population, the period and any weights. Check for duplicate keys, gaps and changed definitions before you join anything.
- State the operation and its reference: percent of what, higher than which year. Try one other denominator or grouping. If the conclusion changes, say so in the text.
- Recompute the headline from the unrounded values, including the rows you do not show. "Only two countries" is a claim about all of them.
- A difference on a page is no proof of a cause or of statistical significance.

One or two numbers belong in a sentence. For exact lookup with no pattern, use a table.

## 2. Choose the form by what the reader does

| The reader wants to | Form | The mistake to rule out |
|---|---|---|
| Compare close values, or check them against a limit | `dots`, one period | Two dots that look equal: the exact value is printed beside each |
| See how far each one moved | `dots`, two periods | Reading the longest line as the highest value |
| Judge size | `bars` | A cut baseline; bars always start at zero |
| See who overtook whom | `slope`, exactly two periods | Hiding what happened between them |
| Follow one path, or a few | `trend`, up to six series | A gap drawn as if it were measured |
| Compare the shape of many paths | `multiples`, one shared scale | Panels on different scales |
| Look up numbers and glance at the shape | `sparklines`, a table row per series | Comparing heights across rows: every line has its own scale |
| See the spread and who sits where | `strip`, five values or more | An average standing in for a wide range |
| See whether two measures go together | `scatter`, five rows or more | Reading an association as a cause |
| Compare parts of a whole | `shares`, two to five parts | Parts that overlap or miss a remainder; the total must match |
| Find a regional pattern in Europe | `tiles`, equal squares | A large country looking important because it is large. Use rates, never counts |

If one figure carries the answer, name it with `"lead": "map"` at the top level of the findings file, using its `id`. It then stands beside the answer instead of in its section. A report opens with a lead figure or with a cover picture, one of the two.

Before you settle, name the closest alternative and the reading error it would invite. If you cannot name one, look again.

Set `"emphasis": true` on what the title names and leave the rest grey. If two unrelated things need it, you have two figures. Rows sort by value; set `"ordered": true` on `dots` or `bars` when they have an order of their own, such as decades or age groups.

There is no log scale, forecast, geographic map or density plot here. If the comparison needs one, say so and use another tool; keep the ledger as the data source.

## 3. Write the words around it

- `title`: the finding, in a sentence a reader could disagree with.
- `unit`: the measure, the population and the period.
- `key`: the one number that stands for the figure, as `{"series": "Denmark", "period": "2025", "suffix": "%"}`. It is looked up in the chart's own data. The report opens with the answer, then lists every title with its key number, so read the titles in a row: together they should make the case. Up to five share one row. Round with `"digits": 2`, since the chart keeps the exact value, and name the measure with `"unit": "/kWh"`. If the title is longer than about five words, give the row a shorter one with `"finding"`.
- `**words**` in `answer` and `text` get the highlight, the same colour as the emphasised marks. Highlight the finding, once per paragraph at most. If everything is highlighted, nothing is.
- `note`: what changes the reading, such as a break in series, provisional values or a year nobody surveyed. The report adds the axis range, the gaps and the meaning of open marks by itself.

## Format

```json
{
  "schema": "agentic-research/findings@1",
  "title": "…", "question": "…", "scope": "…", "date": "2026-12-21",
  "answer": "The answer first, with its condition.",
  "ledger": "evidence.json",
  "sections": [
    {"heading": "…", "text": ["One or more paragraphs."], "claims": ["ai-dk"],
     "charts": [
       {"id": "adoption", "form": "trend", "title": "…", "unit": "Percent of enterprises, 10+ employees",
        "note": "…", "key": {"series": "Denmark", "period": "2023", "suffix": "%"}, "limit": {"min": 20, "label": "target:"},
        "series": [
          {"name": "Denmark", "claim": "ai-dk", "emphasis": true,
           "points": [{"period": "2021", "value": 23.89}, {"period": "2023", "value": 15.17}, {"period": "2025", "value": null}]}
        ]}
     ]}
  ]
}
```

- `period`: `YYYY`, `YYYY-S1`, `YYYY-Q1`, `YYYY-MM` or `YYYY-MM-DD`; one format per chart. Time is drawn to scale, so uneven gaps stay uneven.
- `claim`: on the series, or on a point to override it. `text` needs `claims` or a chart in its section.
- `limit`: `min`, `max` or both, inclusive; on `dots`, `bars` and `trend`.
- `shares`: the chart lists `parts` and an optional `highlight`; each series has a `total`, and points use `part` in place of `period`. Every part needs a value, even 0.
- `scatter`: the chart names the horizontal measure in `against`; each point adds `against`, with `against_claim` on the point or series when another claim supports it.
- `tiles`: each series has a `place`, using Eurostat codes such as `DE` and `EL`.
- `low` and `high` on a `dots` point draw an interval. Name its kind and coverage in the chart's `interval`, for example "95% confidence interval". Overlapping intervals are no significance test.

## One claim per series

Record a series as one claim, with its pairs exactly as published:

```json
{"id": "ai-dk", "statement": "Share of enterprises using AI, Denmark, by year", "status": "supported",
 "evidence": [{"source_id": "eurostat-ai", "locator": "Denmark (DK)", "value": "2021: 23.89; 2023: 15.17; 2024: 27.58"}]}
```

The report compares each plotted value with the pair for its period or part. A typo or two swapped years prints a `never states` warning in the terminal and in the margin note beside the answer. Fix the data and keep the claim. A value you calculated is an `inference` whose note shows the arithmetic.

| Claim | Drawn as |
|---|---|
| supported | filled mark |
| inference, conflicting | open mark, explained in the margin |
| unverified, or `null` | nothing: the gap stays open and is named |

Never fill a gap with zero, an average or a neighbouring year.

## 4. Check the result

1. Trace the minimum, the maximum and the closest pair that matters from the source to the printed label.
2. Trace one exception: a gap, a break or an open mark.
3. Read the title against the picture. Then read it against the rows you left out.
4. Open the page wide and at phone width, and print it to A4. Look for labels that collide.
5. Report separately what you calculated, what you looked at and what you did not check.

The page needs no scripts or network. Each figure carries its numbers in a table, so nothing depends on hover or colour.

## With Humane installed

When the `humane` plugin is available, use `humane:data-visualisation` for a comparison this table does not settle and `humane:art-direction` when the look itself is open. Pass them the question, the verified values and the caveats. The ledger stays the only source of numbers.

Worked examples: `examples/ai-adoption-europe`, `examples/electricity-prices-europe`, `examples/co2-observation`.

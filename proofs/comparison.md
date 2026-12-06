# Proof: weighted generator vs hard gates

Dataset: elimination-research's shaver example, 7 candidates, device price ceiling €200.
The old generator ran end to end as a subprocess; the plugin ran `shortlist.build` on the same values.

| Scenario | Change | Old: eligible / excluded / missing from both | Plugin: eligible / excluded / pending |
|---|---|---|---|
| Unchanged dataset | All 7 prices known. | 5 / 2 / **0** | 5 / 2 / 0 |
| One price unknown | Remington X7 Limitless XR1775: price set to null. | 4 / 2 / **1** (remington-x7-limitless-xr1775) | 4 / 2 / 1 (remington-x7-limitless-xr1775) |
| Price exactly on the limit | Braun Series 9 Pro+ 9577cc: price set to 200. | 6 / 1 / **0** | 6 / 1 / 0 |
| One quality metric missing | Philips S9000 Prestige SP9840/32: effectiveness removed. | **crashed**: `KeyError: 'effectiveness'` | 5 / 2 / 0 |
| Price basis unclear | Remington X7 Limitless XR1775: price known, tax basis not confirmed. | 5 / 2 / **0** | 4 / 2 / 1 (remington-x7-limitless-xr1775) |

## Reading

- **Agreement.** With complete data both apply the €200 ceiling inclusively and agree, including a price exactly on the limit.
- **Unknown price.** The old generator flags it `within_price_limit: null`: neither eligible nor excluded, and there is no pending group to show it in. The plugin lists it as pending.
- **Missing quality metric.** The old weighted scorer requires every metric and stops with a KeyError. Hard gates only read the gated criterion.
- **Unclear basis.** The old dataset cannot mark a number as unverified, so a price without a confirmed tax basis counts as eligible. In the plugin that observation cites an unverified claim and the candidate stays pending.
- **Not compared.** The old generator also ranks by weighted score, cost-benefit and Pareto frontier; the plugin deliberately does not rank. These results are not interchangeable.

Regenerate with `python3 proofs/compare_scorers.py`.

"""Generate the refresh-at-scale fixtures (run once; outputs are committed).

40 vendors x 3 claims. The refresh changes every checked_on date (noise) and four real things:
- v07-monthly-calls (decision premise): 1,000 -> 950, below the 1,000 limit -> decision affected
- v03 (decision premise): pricing page moved to a new URL, same value -> review, not a reversal
- v12-price: reworded, same value, not a premise
- v15: source could not be re-read -> its three claims are rechecks, not failures
"""
import json, copy, sys
from pathlib import Path
out = Path(sys.argv[1])
names = ["Acorn", "Birch", "Cedar", "Delta", "Ember", "Fjord", "Garnet", "Harbor", "Indigo", "Juniper",
         "Kestrel", "Linden", "Meadow", "Nimbus", "Onyx", "Pike", "Quill", "Raven", "Sable", "Tundra",
         "Umber", "Vesper", "Willow", "Xenon", "Yarrow", "Zephyr", "Aster", "Basalt", "Cobalt", "Dune",
         "Eider", "Flint", "Gale", "Heron", "Iris", "Jasper", "Kelp", "Loam", "Moss", "Nettle"]
calls = [1500, 800, 1500, 2000, 500, 1200, 1000, 3000, 250, 1000] * 4
price = [0, 9, 0, 19, 0, 29, 0, 49, 5, 0] * 4
src, claims = [], []
for i, n in enumerate(names, 1):
    v = f"v{i:02d}"
    sid = f"{v}-pricing"
    src.append({"id": sid, "title": f"{n} Search pricing", "url": f"https://{n.lower()}.example.com/pricing",
                "checked_on": "2026-12-05", "status": "read", "route": "browser", "authority": "owner"})
    c, p = calls[i - 1], price[i - 1]
    claims += [
        {"id": f"{v}-no-card", "statement": f"{n} Search needs no payment card at signup", "status": "supported",
         "reviewed_by": "agent:claude", "evidence": [{"source_id": sid, "locator": "Free plan", "value": "No credit card required."}]},
        {"id": f"{v}-monthly-calls", "statement": f"{n} Search's free plan includes {c:,} search calls a month", "status": "supported",
         "reviewed_by": "agent:claude", "evidence": [{"source_id": sid, "locator": "Free plan; Limits", "value": f"{c:,} calls per month"}]},
        {"id": f"{v}-price", "statement": f"{n} Search's first paid plan costs €{p} a month" if p else f"{n} Search has no paid plan below enterprise",
         "status": "supported", "reviewed_by": "agent:claude",
         "evidence": [{"source_id": sid, "locator": "Plans", "value": f"€{p}/month" if p else "Free, then Enterprise (contact sales)"}]},
    ]
old = {"schema_version": 1,
       "question": "Which search APIs meet the pilot's limits: no payment card and at least 1,000 free search calls a month?",
       "sources": src, "claims": claims,
       "decision_claim_ids": ["v03-no-card", "v03-monthly-calls", "v07-no-card", "v07-monthly-calls"]}
new = copy.deepcopy(old)
for s in new["sources"]:
    s["checked_on"] = "2027-01-05"
S = {s["id"]: s for s in new["sources"]}
C = {c["id"]: c for c in new["claims"]}
C["v07-monthly-calls"]["statement"] = "Garnet Search's free plan includes 950 search calls a month"
C["v07-monthly-calls"]["evidence"][0]["value"] = "950 calls per month"
S["v03-pricing"]["url"] = "https://cedar.example.com/plans/search"
C["v12-price"]["statement"] = "Linden Search's cheapest paid plan is €9 per month"
S["v15-pricing"]["status"] = "blocked"
for k in ("v15-no-card", "v15-monthly-calls", "v15-price"):
    C[k].update(status="unverified", evidence=[], note="Source could not be re-read on 2027-01-05")
out.mkdir(parents=True, exist_ok=True)
(out / "evidence-2026-12.json").write_text(json.dumps(old, indent=1, ensure_ascii=False))
(out / "evidence-2027-01.json").write_text(json.dumps(new, indent=1, ensure_ascii=False))

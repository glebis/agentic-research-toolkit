#!/usr/bin/env python3
"""Run the standalone elimination-research generator and the plugin's hard gates on
the same shaver dataset under four scenarios; write proofs/comparison.md.

The old generator runs end to end as a subprocess (it is not imported or modified).
Requires the standalone skill at ~/.claude/skills/elimination-research.
"""
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "agentic-research" / "lib"))
from agentic_research import shortlist  # noqa: E402

SKILL = Path.home() / ".claude/skills/elimination-research"
DATASET = SKILL / "assets/examples/consumer_goods_dataset.example.json"
LIMIT = 200


def old_run(data):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "dataset.json"
        src.write_text(json.dumps(data), encoding="utf-8")
        res = subprocess.run([sys.executable, str(SKILL / "scripts/generate_elimination_report.py"),
                              "--dataset", str(src), "--output-dir", str(Path(tmp) / "out"),
                              "--max-price-eur", str(LIMIT)], capture_output=True, text=True)
        if res.returncode:
            return {"error": res.stderr.strip().splitlines()[-1]}
        report = json.loads((Path(tmp) / "out/final_report.json").read_text(encoding="utf-8"))
    # The old report keeps one within_price_limit flag per candidate: True, False or None.
    flag = {r["candidate_id"]: r.get("within_price_limit") for r in report["candidate_data"]}
    return {"eligible": [k for k, v in flag.items() if v is True],
            "excluded": [k for k, v in flag.items() if v is False]}


def new_run(data):
    """Same candidates through the plugin: one ledger claim per known price."""
    sources = [{"id": "dataset", "url": "https://example.org/shaver-dataset", "checked_on": "2026-12-06",
                "status": "read", "route": "imported", "authority": "aggregator"}]
    claims, cands = [], []
    for c in data["candidates"]:
        price = c.get("device_price_eur")
        obs = {}
        if price is not None:
            cid = f"{slug(c['id'])}-price"
            status = c.get("_claim_status", "supported")
            claim = {"id": cid, "statement": f"{c['name']} costs {price} EUR", "status": status,
                     "evidence": [{"source_id": "dataset", "locator": f"{c['id']}.device_price_eur", "value": str(price)}]}
            if status != "supported":
                claim["note"] = "Price seen without its tax basis"
            claims.append(claim)
            obs["price"] = {"value": price, "claim": cid}
        cands.append({"id": slug(c["id"]), "name": c["name"], "observations": obs})
    book = {"schema_version": 1, "question": "Which shavers fit the budget?", "sources": sources,
            "claims": claims, "decision_claim_ids": []}
    sl = shortlist.build({"schema": shortlist.SCHEMA, "title": "Shavers", "question": "Which shavers fit?",
                          "scope": "Device price only.", "date": "2026-12-06", "decision": "Proof run.",
                          "ledger": book, "criteria": [{"id": "price", "title": "Device price", "unit": "EUR", "max": LIMIT}],
                          "candidates": cands})
    out = {"eligible": [], "excluded": [], "pending": []}
    for s in sl.standings:
        out[s.status].append(s.candidate["id"])
    return out


def slug(text):
    return text.lower().replace("_", "-")


def scenarios(base):
    yield "Unchanged dataset", "All 7 prices known.", base
    data = copy.deepcopy(base)
    victim = data["candidates"][-1]
    data["candidates"][-1]["device_price_eur"] = None
    yield "One price unknown", f"{victim['name']}: price set to null.", data
    data = copy.deepcopy(base)
    data["candidates"][0]["device_price_eur"] = LIMIT
    yield "Price exactly on the limit", f"{data['candidates'][0]['name']}: price set to {LIMIT}.", data
    data = copy.deepcopy(base)
    del data["candidates"][1]["metrics"]["effectiveness"]
    yield "One quality metric missing", f"{data['candidates'][1]['name']}: effectiveness removed.", data
    data = copy.deepcopy(base)
    cheap = min(data["candidates"], key=lambda c: c["device_price_eur"])
    cheap["_claim_status"] = "unverified"
    yield "Price basis unclear", f"{cheap['name']}: price known, tax basis not confirmed.", data


def ids(rows):
    return ", ".join(slug(r) for r in rows) or "—"


def main():
    base = json.loads(DATASET.read_text(encoding="utf-8"))
    lines = ["# Proof: weighted generator vs hard gates", "",
             f"Dataset: elimination-research's shaver example, {len(base['candidates'])} candidates, device price ceiling €{LIMIT}.",
             "The old generator ran end to end as a subprocess; the plugin ran `shortlist.build` on the same values.", "",
             "| Scenario | Change | Old: eligible / excluded / missing from both | Plugin: eligible / excluded / pending |",
             "|---|---|---|---|"]
    for name, change, data in scenarios(base):
        old = old_run({k: v for k, v in data.items()})
        new = new_run(data)
        all_ids = {slug(c["id"]) for c in data["candidates"]}
        if "error" in old:
            old_cell = f"**crashed**: `{old['error'][:90]}`"
        else:
            seen = {slug(x) for x in old["eligible"] + old["excluded"] if x}
            old_cell = f"{len(old['eligible'])} / {len(old['excluded'])} / **{len(all_ids - seen)}**" + (
                f" ({ids(sorted(all_ids - seen))})" if all_ids - seen else "")
        new_cell = f"{len(new['eligible'])} / {len(new['excluded'])} / {len(new['pending'])}" + (
            f" ({ids(new['pending'])})" if new["pending"] else "")
        lines.append(f"| {name} | {change} | {old_cell} | {new_cell} |")
    lines += ["", "## Reading", "",
              "- **Agreement.** With complete data both apply the €200 ceiling inclusively and agree, including a price exactly on the limit.",
              "- **Unknown price.** The old generator flags it `within_price_limit: null`: neither eligible nor excluded, and there is no pending group to show it in. The plugin lists it as pending.",
              "- **Missing quality metric.** The old weighted scorer requires every metric and stops with a KeyError. Hard gates only read the gated criterion.",
              "- **Unclear basis.** The old dataset cannot mark a number as unverified, so a price without a confirmed tax basis counts as eligible. In the plugin that observation cites an unverified claim and the candidate stays pending.",
              "- **Not compared.** The old generator also ranks by weighted score, cost-benefit and Pareto frontier; the plugin deliberately does not rank. These results are not interchangeable.",
              "", "Regenerate with `python3 proofs/compare_scorers.py`."]
    (HERE / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

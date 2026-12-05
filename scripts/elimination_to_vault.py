#!/usr/bin/env python3
"""Project an evidence-backed hard-gate shortlist into OKF notes and catalogue input."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit


def index(rows):
    out = {}
    for row in rows:
        key = row["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", key) or key in out:
            raise ValueError(f"Invalid or duplicate ID: {key}")
        out[key] = row
    if not out:
        raise ValueError("An input group is empty.")
    return out


def evaluate(candidate, criteria, sources):
    failed, unknown = [], []
    for key, rule in criteria.items():
        value = candidate["metrics"].get(key)
        if value is not None and (type(value) not in (int, float) or not 0 <= value < float("inf")):
            raise ValueError(f"Invalid numeric observation: {candidate['id']}/{key}")
        refs = candidate["source_refs"].get(key, [])
        if any(ref not in sources for ref in refs):
            raise ValueError(f"Unknown source on {candidate['id']}/{key}")
        if value is None or not refs:
            unknown.append(key)
        elif value < rule["minimum"]:
            failed.append(key)
    return ("excluded" if failed else "pending" if unknown else "eligible"), failed, unknown


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def note(path, kind, title, body, **meta):
    fields = dict(type=kind, title=title, status="draft", **meta)
    fm = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items())
    path.write_text(f"---\n{fm}\n---\n\n# {title}\n\n{body}\n", encoding="utf-8")


def format_catalogue_intro(path):
    """Style this edition without changing the shared catalogue template."""
    html = path.read_text(encoding="utf-8")
    pattern = r'(<section class=")hero(" aria-labelledby="page-title"><h1 id="page-title">.*?</h1>)<p class="dek">(.*?)</p>(</section>)'
    def stack(match):
        paragraphs = "".join(f"<p>{text}</p>" for text in match[3].split("\n\n") if text.strip())
        return f'{match[1]}hero research-hero{match[2]}<div class="dek">{paragraphs}</div>{match[4]}'
    html, count = re.subn(pattern, stack, html, flags=re.DOTALL)
    if count != 1:
        raise ValueError("The catalogue intro markup changed; inspect the renderer before republishing.")
    css = (".hero.research-hero{grid-template-columns:minmax(0,1fr);align-items:start;padding-right:0}"
           ".research-hero .dek{max-width:65ch;margin:0}"
           ".research-hero .dek p{margin:0}"
           ".research-hero .dek p+p{margin-top:0.75em}")
    html = html.replace("</style>", f"{css}\n</style>", 1)
    path.write_text(html, encoding="utf-8")


def render(data, out, vault_tool, build_tool):
    criteria, sources, candidates = (index(data[key]) for key in ("criteria", "sources", "candidates"))
    for source in sources.values():
        u = urlsplit(source["url"])
        if u.scheme != "https" or not u.hostname or u.username or u.password or re.search(r"[\s)]", source["url"]):
            raise ValueError("Invalid source URL for catalogue.")
    results = {key: evaluate(row, criteria, sources) for key, row in candidates.items()}
    out.mkdir()
    vault, cat = out / "vault", out / "catalogue"
    subprocess.run([sys.executable, str(vault_tool), "init", str(vault), "--title", data["title"], "--profile", "research"], check=True, stdout=subprocess.DEVNULL)
    cat.mkdir()
    for folder in ("criteria", "candidates"):
        (vault / folder).mkdir()
    for key, rule in criteria.items():
        note(vault / "criteria" / f"{key}.md", "Criterion", rule["title"], f"Required minimum: {rule['minimum']} ({rule['unit']}). Unverified values stay pending.", criterion_id=key, minimum=rule["minimum"])
    for key, source in sources.items():
        note(vault / "sources" / f"{key}.md", "Source", source["title"], f"[Official page]({source['url']}) · {source['locator']}\n\n{source['note']}", source_url=source["url"], checked_on=data["date"])
    items = []
    summary = []
    for key, row in candidates.items():
        status, failed, unknown = results[key]
        explanation = "; ".join([*(f"Below minimum: {criteria[k]['title']}" for k in failed), *(f"Not verified: {criteria[k]['title']}" for k in unknown)]) or "All documented thresholds met."
        refs = list(dict.fromkeys(ref for refs in row["source_refs"].values() for ref in refs))
        details = []
        for k, rule in criteria.items():
            value = row["metrics"].get(k)
            shown = "Unknown" if k in unknown else "Yes" if rule["unit"] == "boolean" and value == 1 else "No" if rule["unit"] == "boolean" else str(value)
            links = ", ".join(f"[{sources[s]['title']}](../sources/{s}.md)" for s in row["source_refs"].get(k, []))
            details.append(f"- [{rule['title']}](../criteria/{k}.md): {shown}" + (f" · {links}" if links else ""))
        note(vault / "candidates" / f"{key}.md", "Candidate", row["name"], f"**{status.title()}.** {explanation}\n\n" + "\n".join(details) + f"\n\n{row['note']}\n\n[Back to the decision](../decisions/shortlist.md)", candidate_id=key, standing=status, sources=[{"id": s, "resource": f"../sources/{s}.md"} for s in refs])
        summary.append(f"- [{row['name']}](../candidates/{key}.md): **{status}**. {explanation}")
        items.append({"id": key, "name": row["name"], "status": status, "checked": data["date"], "url": sources[refs[0]]["url"] if refs else None, "sourceLinks": " · ".join(f"[{s}]({sources[s]['url']})" for s in refs), "calls": row["metrics"].get("monthly_calls") if "monthly_calls" not in unknown else None, "reason": explanation, "note": row["note"]})
    note(vault / "decisions" / "shortlist.md", "Decision", data["title"], f"**Research question:** {data['question']}\n\n**Scope:** {data['scope']}\n\n**Proposed next step:** {data['decision']}\n\n" + "\n".join(summary) + "\n\n[Back to the vault index](../index.md)", workflow_status="proposed")
    for folder, records, label in (("criteria", criteria, "title"), ("sources", sources, "title"), ("candidates", candidates, "name")):
        links = "\n".join(f"- [{row[label]}]({key}.md)" for key, row in records.items())
        (vault / folder / "index.md").write_text(f"# {folder.title()}\n\n{links}\n", encoding="utf-8")
    root_index = vault / "index.md"
    preamble, metadata, _ = root_index.read_text(encoding="utf-8").split("---", 2)
    root_index.write_text(
        f"{preamble}---{metadata}---\n\n# {data['title']}\n\n"
        "- [Research question and decision](decisions/shortlist.md)\n"
        "- [Criteria](criteria/index.md)\n"
        "- [Candidates](candidates/index.md)\n"
        "- [Sources](sources/index.md)\n",
        encoding="utf-8",
    )
    schema = {
        "language": "en", "pageTitle": data["title"], "title": {"lead": data["title"]},
        "dek": f"**The task:** {data['question']}\n\n**Scope:** {data['scope']}\n\n**Next step:** {data['decision']}",
        "noun": {"one": "provider", "many": "providers"}, "storageKey": "search-api-shortlist-20261205",
        "fields": {"sources": "sourceLinks"}, "images": False,
        "verification": {"values": [["eligible", "Eligible", "ok"], ["excluded", "Excluded", "alert"], ["pending", "Pending", "warn"]]},
        "measures": [{"key":"calls","field":"calls","label":"Basic search calls per month","better":"high","format":"integer"}],
        "card":[{"label":"Eligibility","field":"reason"},{"label":"Scope note","field":"note"}],
        "table":[{"label":"Eligibility","show":[{"field":"reason"}]}],
        "detail":{"fields":[{"label":"Eligibility","field":"reason"},{"label":"Scope note","field":"note"}]}
    }
    write_json(cat / "catalogue.json", schema)
    write_json(cat / "snapshot.json", {"date": data["date"], "label": data["date"]})
    write_json(cat / "items.json", items)
    subprocess.run([sys.executable, str(vault_tool), "audit", str(vault)], check=True)
    subprocess.run([sys.executable, str(build_tool), "--project", str(cat), "--output", str(out / "catalogue.html")], check=True)
    format_catalogue_intro(out / "catalogue.html")
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path, help="New directory; existing paths are never overwritten.")
    p.add_argument("--vault-tool", type=Path, required=True)
    p.add_argument("--catalogue-builder", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(render(json.loads(a.input.read_text()), a.output.resolve(), a.vault_tool, a.catalogue_builder)))


if __name__ == "__main__":
    main()

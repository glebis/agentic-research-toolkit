#!/usr/bin/env python3
"""Render a sourced shortlist as a standalone Swiss-style report."""
import argparse
from datetime import date
from html import escape
import json
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

from elimination_to_vault import evaluate, index

TEMPLATE = Path(__file__).resolve().parents[1] / "templates/research-swiss/report.html"


def render(data, template=TEMPLATE, *, sidenotes=False):
    criteria, sources, candidates = (index(data[key]) for key in ("criteria", "sources", "candidates"))
    date_label = date.fromisoformat(data["date"]).strftime("%d %b %Y").lstrip("0")
    numbered = {key: n for n, key in enumerate(sources, start=1)}
    states = {"eligible": "Eligible for trial", "excluded": "Excluded for this trial", "pending": "Pending evidence"}
    articles = []
    for key, candidate in candidates.items():
        state, failed, unknown = evaluate(candidate, criteria, sources)
        refs = list(dict.fromkeys(ref for k in criteria for ref in candidate["source_refs"].get(k, [])))
        parts = []
        for field, rule in criteria.items():
            value = candidate["metrics"].get(field)
            if field in unknown:
                value = "Unverified"
            elif rule["unit"] == "boolean":
                value = "Yes" if value == 1 else "No"
            else:
                value = f"{value:,g} {rule['unit']}"
            parts.append(f"{rule['title']}: {value}")
        fail_note = " ".join(f"Below the required minimum for {criteria[k]['title'].lower()}." for k in failed)
        ref_links = " ".join(f'<a href="#src-{numbered[r]}" aria-label="Source {numbered[r]}">[{numbered[r]}]</a>' for r in refs)
        content = (
            f'<p class="status">{states[state]}</p>'
            f'<h3>{escape(candidate["name"])}</h3>'
            f'<p class="metric">{escape(" · ".join(parts))}</p>'
            f'<p>{escape(" ".join(filter(None, (fail_note, candidate["note"]))))} '
            f'<span class="refs">{ref_links}</span></p>'
        )
        if sidenotes:
            notes = "".join(
                f'<p><b><a href="#src-{numbered[r]}">[{numbered[r]}]</a> {escape(sources[r]["title"])}</b> '
                f'{escape(sources[r].get("note", "") or sources[r]["locator"])}</p>' for r in refs
            )
            aside = f'<aside class="sidenote" aria-label="Evidence notes">{notes}</aside>' if notes else ''
            content = f'<div class="result-copy">{content}</div>{aside}'
        articles.append(f'<article class="result" id="{key}">{content}</article>')
    source_lines = []
    for key, source in sources.items():
        url = urlsplit(source["url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError(f"{key}: expected a public HTTPS source")
        label = f'{source["title"]} · {source["locator"]}'
        link = escape(source["url"], quote=True)
        source_lines.append(f'<li id="src-{numbered[key]}">{escape(label)}<a class="source-url" href="{link}">{link}</a></li>')
    return Template(template.read_text(encoding="utf-8")).substitute(
        title=escape(data["title"]), edition=escape(date_label), question=escape(data["question"]),
        scope=escape(data["scope"]), decision=escape(data["decision"]),
        results="\n".join(articles), sources="\n".join(source_lines),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(render(json.loads(args.input.read_text(encoding="utf-8"))), encoding="utf-8")


if __name__ == "__main__":
    main()
